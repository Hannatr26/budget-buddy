"""Rehearse by default; --apply commits schema only after rolled-back tests."""
import argparse
from pathlib import Path
from uuid import UUID, uuid4
import psycopg
from dotenv import dotenv_values


def main():
    if not __debug__:
        raise SystemExit("Do not run migration with Python optimization enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument('--env', default='.env')
    parser.add_argument('--owner', required=True, type=UUID)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    env = dotenv_values(args.env, interpolate=False)
    if args.apply and (not env.get('DB_APP_PASSWORD') or len(env['DB_APP_PASSWORD']) < 32):
        raise SystemExit('Configure a strong DB_APP_PASSWORD first')
    kwargs = dict(host=env['DB_HOST'], port=env.get('DB_PORT','5432'),
                  dbname=env.get('DB_NAME','postgres'), user=env['DB_USER'],
                  password=env['DB_PASSWORD'], sslmode=env.get('DB_SSLMODE','require'), connect_timeout=15)
    if env.get('DB_SSLROOTCERT'):
        kwargs['sslrootcert'] = env['DB_SSLROOTCERT']
    if kwargs['sslmode'] not in ('require','verify-ca','verify-full'):
        raise SystemExit('Encrypted connection required')
    with psycopg.connect(**kwargs) as conn:
        try:
            conn.execute("SET LOCAL lock_timeout = '5s'")
            conn.execute("SELECT set_config('budget_buddy.migration_owner', %s, true)", (str(args.owner),))
            conn.execute(Path(__file__).with_name('multiuser_schema.sql').read_text())
            conn.execute("SAVEPOINT security_tests")
            # Temporarily grant role to current admin for testing. Rolled back below.
            from psycopg import sql
            admin = conn.execute('SELECT current_user').fetchone()[0]
            conn.execute(sql.SQL('GRANT budget_buddy_app TO {}').format(sql.Identifier(admin)))
            conn.execute('SET LOCAL ROLE budget_buddy_app')
            tables = ('income','categories','transactions')
            def counts(uid):
                conn.execute("SELECT set_config('budget_buddy.user_id', %s, true)", (uid,))
                return tuple(conn.execute(sql.SQL('SELECT count(*) FROM budget_buddy.{}').format(sql.Identifier(t))).fetchone()[0] for t in tables)
            for t in tables:
                assert conn.execute('SELECT row_security_active(%s::regclass)', ('budget_buddy.'+t,)).fetchone()[0], 'RLS inactive'
            assert counts(str(args.owner)) == (1,14,13), 'Owner count mismatch'
            print('Owner visibility: 1 income, 14 categories, 13 transactions')
            assert counts(str(uuid4())) == (0,0,0), 'Other identity can read records'
            print('Unrelated identity: 0 income, 0 categories, 0 transactions')
            assert counts('') == (0,0,0), 'Missing identity can read records'
            print('Missing identity: 0 income, 0 categories, 0 transactions')
            print('RLS read checks passed under restricted role')
            counts(str(args.owner))
            before = conn.execute('SELECT sum(amount) FROM budget_buddy.income').fetchone()[0]
            ids = []
            for amount, source in [(100, 'Test salary'), (200, 'Test freelance')]:
                ids.append(conn.execute("INSERT INTO budget_buddy.income(amount,source,received_on) VALUES (%s,%s,CURRENT_DATE) RETURNING id", (amount,source)).fetchone()[0])
            assert counts(str(args.owner)) == (3,14,13)
            assert conn.execute('SELECT sum(amount) FROM budget_buddy.income').fetchone()[0] == before + 300
            print('Multiple income entries and aggregate total verified')
            counts(str(uuid4()))
            assert conn.execute('UPDATE budget_buddy.income SET amount=1 WHERE id=%s', (ids[0],)).rowcount == 0
            assert conn.execute('DELETE FROM budget_buddy.income WHERE id=%s', (ids[0],)).rowcount == 0
            try:
                with conn.transaction():
                    conn.execute("INSERT INTO budget_buddy.income(user_id,amount,source) VALUES (%s,1,'Unauthorized test')", (args.owner,))
            except psycopg.errors.InsufficientPrivilege:
                pass
            else:
                raise RuntimeError('Cross-user insert was not rejected')
            print('Cross-user income update, delete and insert blocked')
            counts(str(args.owner))
            assert conn.execute('SELECT sum(amount) FROM budget_buddy.income').fetchone()[0] == before + 300
            # Remove every test write, temporary grant and session setting.
            conn.execute("ROLLBACK TO SAVEPOINT security_tests")
            conn.execute("RELEASE SAVEPOINT security_tests")
            assert conn.execute('SELECT current_user').fetchone()[0] == admin
            assert tuple(conn.execute(sql.SQL('SELECT count(*) FROM budget_buddy.{}').format(sql.Identifier(t))).fetchone()[0] for t in tables) == (1,14,13)
            assert conn.execute('SELECT sum(amount) FROM budget_buddy.income').fetchone()[0] == before
            if args.apply:
                # Encrypt locally so the SQL statement does not contain the cleartext password.
                conn.execute("SET LOCAL password_encryption = 'scram-sha-256'")
                verifier = conn.pgconn.encrypt_password(env['DB_APP_PASSWORD'].encode(), b'budget_buddy_app').decode()
                if not verifier.startswith('SCRAM-SHA-256$'):
                    raise RuntimeError('Expected SCRAM password verifier')
                conn.execute(sql.SQL('ALTER ROLE budget_buddy_app LOGIN PASSWORD {}').format(sql.Literal(verifier)))
                conn.commit()
            else:
                conn.rollback()
        except Exception:
            conn.rollback()
            raise
    print('MIGRATION COMMITTED — test records rolled back' if args.apply else 'DRY RUN PASSED — all changes rolled back')

if __name__ == '__main__':
    main()
