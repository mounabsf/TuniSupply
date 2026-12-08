import { api } from "../api.js";

export class ApiError extends Error {
  constructor(message, fields = null, status = 0) {
    super(message);
    this.name = "ApiError";
    this.fields = fields;
    this.status = status;
  }
}

export async function recommanderGrossistes({ zone, quantite, limite = 5 }) {
  const params = new URLSearchParams({
    zone,
    quantite: String(quantite),
    limite: String(limite),
  });

  try {
    return await api.get(`/fournisseurs/recommandation/?${params}`);
  } catch (error) {
    const fields = {};
    for (const key of ["zone", "quantite", "limite"]) {
      if (error[key]) fields[key] = error[key];
    }
    throw new ApiError(
      error.detail || error.zone?.[0] || error.quantite?.[0] || "Impossible de rechercher un grossiste.",
      Object.keys(fields).length ? fields : null,
      error.status,
    );
  }
}
