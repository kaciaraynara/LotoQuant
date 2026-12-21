const API_BASE = import.meta.env.VITE_API_URL || "https://loto-quant-a2s8.vercel.app/api/v1";

function getHeaders() {
  const token = localStorage.getItem("lotoquant_token");
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { ...getHeaders(), ...(options.headers || {}) },
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || "Erro ao comunicar com o motor LotoPrime.");
  }
  return data;
}

export const api = {
  register: (full_name, email, password) =>
    request("/auth/register", { method: "POST", body: JSON.stringify({ full_name, email, password }) }),
  login: (email, password) =>
    request("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  me: () => request("/auth/me"),
  syncModality: (modality, backfill = 10) => request(`/cron/sync?modality=${modality}&backfill=${backfill}`),
  getModalities: () => request("/engine/modalities"),
  getJackpots: () => request("/engine/jackpots"),
  getCalibration: (modality) => request(`/engine/calibration/${modality}`),
  getDailyPicks: () => request("/engine/daily-picks"),
  postDrawAudit: (payload) => request("/engine/post-draw-audit", { method: "POST", body: JSON.stringify(payload) }),
    autoCheckBatch: async (bets) => {
    const entries = await Promise.all(
      (bets || []).map(async (b) => {
        try {
          const rep = await request("/engine/post-draw-audit", {
            method: "POST",
            body: JSON.stringify({
              modality: b.modality,
              bet_numbers: b.numbers,
              target_contest: b.target_contest || null,
              apply_learning: false,
            }),
          });
          return [String(b.id), rep];
        } catch {
          return [String(b.id), null];
        }
      })
    );
    return { results: Object.fromEntries(entries.filter(([, v]) => v !== null)) };
  },
  evaluateEv: (payload) =>
    request("/engine/syndicate-ev", { method: "POST", body: JSON.stringify(payload) }),
  generate: (payload) =>
    request("/engine/generate", { method: "POST", body: JSON.stringify(payload) }),
  closing: (payload) =>
    request("/engine/closing", { method: "POST", body: JSON.stringify(payload) }),
  simulateSyndicate: (payload) =>
    request("/engine/syndicate/simulate", { method: "POST", body: JSON.stringify(payload) }),
  backtest: (modality, numbers) =>
    request("/engine/backtest", { method: "POST", body: JSON.stringify({ modality, numbers }) }),
  upgradePlan: (user_email, plan_tier) =>
    request("/billing/webhook", {
      method: "POST",
      body: JSON.stringify({ event: "PAYMENT_CONFIRMED", user_email, plan_tier }),
    }),
};

