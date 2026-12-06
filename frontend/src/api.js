
async function request(
    endpoint,
    method = "GET",
    data = null
  ) {
    const options = {
      method,
      headers: {
        "Content-Type": "application/json",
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
  
    const result = await response.json();
  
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
  
  export const api = {
  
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
  
    updateIncome: (data) =>
      request("/income", "POST", data),
  
    editTransaction: (id, data) =>
      request(`/transactions/${id}`, "PATCH", data),
  
    reverseTransaction: (id) =>
      request(`/transactions/${id}`, "DELETE"),
  };
  