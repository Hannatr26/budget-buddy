import { supabase } from "./supabase";

export function createApi(userId) {

async function request(
    endpoint,
    method = "GET",
    data = null
  ) {
    const { data: { session }, error } = await supabase.auth.getSession();
    if (error || !session || session.user.id !== userId) throw new Error("Session expired or changed. Sign in again.");
    const options = {
      method,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.access_token}`,
      },
      cache: "no-store",
    };
  
    if (data !== null) {
      options.body = JSON.stringify(data);
    }
  
    const response = await fetch(
      `/api${endpoint}`,
      options
    );
  
    const result = await response.json().catch(() => ({}));
  
    if (!response.ok) {
      const detail = result.detail;
  
      throw new Error(
        typeof detail === "string"
          ? detail
          : JSON.stringify(detail || "Request failed")
      );
    }
  
    return result;
  }
  
  return {
  
    getSummary: () =>
      request("/summary"),
  
    getCategories: () =>
      request("/categories"),
  
    getTransactions: () =>
      request("/transactions"),
  
    createCategory: (data) =>
      request("/categories", "POST", data),
  
    updateAllocation: (id, data) =>
      request(
        `/categories/${id}/allocation`,
        "PATCH",
        data
      ),
  
    recordTransaction: (data) =>
      request("/transactions", "POST", data),
  
    getIncome: () => request("/income"),
    addIncome: (data) => request("/income", "POST", data),
    editIncome: (id, data) => request(`/income/${id}`, "PATCH", data),
    reverseIncome: (id) => request(`/income/${id}`, "DELETE"),
  
    editTransaction: (id, data) =>
      request(`/transactions/${id}`, "PATCH", data),
  
    reverseTransaction: (id) =>
      request(`/transactions/${id}`, "DELETE"),
  };
  
}