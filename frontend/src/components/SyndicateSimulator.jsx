import { useState } from "react";
import {
  Layers,
  Users,
  ShieldCheck,
  Sparkles,
  BookmarkPlus,
  BookmarkCheck,
  Copy,
  Check,
  Trash2,
  SlidersHorizontal,
  TrendingUp,
} from "lucide-react";
import { api } from "../services/api";

export default function SyndicateSimulator({
  selectedMod,
  currentSpec,
  universe,
  calibration,
  closingPool,
  setClosingPool,
  guaranteeHits,
  setGuaranteeHits,
  conditionHits,
  setConditionHits,
  closingResult,
  setClosingResult,
  onSavePoolToNotebook,
  setStatusAlert,
}) {
  const [quotas, setQuotas] = useState(10);
  const [adminFeePct, setAdminFeePct] = useState(0);
  const [maxTickets, setMaxTickets] = useState(24);
  const [includeMirror, setIncludeMirror] = useState(true);
  const [selectedTrevos, setSelectedTrevos] = useState([1, 2, 3]);
  const [loading, setLoading] = useState(false);
  const [copiedIndex, setCopiedIndex] = useState(null);
  const [poolSaved, setPoolSaved] = useState(false);

  const minRequired = (currentSpec?.drawn_count || 6) + 1;

  function toggleNumber(num) {
    setPoolSaved(false);
    if (closingPool.includes(num)) {
      setClosingPool(closingPool.filter((n) => n !== num));
    } else {
      setClosingPool([...closingPool, num].sort((a, b) => a - b));
    }
  }

  function handleAutoSelectTop() {
    if (!calibration?.number_weights) return;
    setPoolSaved(false);
    const targetCount =
      selectedMod === "lotomania"
        ? 50
        : selectedMod === "lotofacil"
        ? 18
        : selectedMod === "quina"
        ? 9
        : 10;

    const ranked = Object.entries(calibration.number_weights)
      .filter(([k]) => !k.includes("_") && !k.startsWith("sec"))
      .sort((a, b) => b[1] - a[1])
      .slice(0, targetCount)
      .map(([k]) => Number(k))
      .sort((a, b) => a - b);

    setClosingPool(ranked);
  }

  async function handleSimulate() {
    if (closingPool.length < minRequired) {
      setStatusAlert({
        type: "error",
        text: `Selecione pelo menos ${minRequired} dezenas para montar o desdobramento desta modalidade.`,
      });
      return;
    }

    setLoading(true);
    setStatusAlert(null);
    setPoolSaved(false);

    try {
      const res = await api.simulateSyndicate({
        modality: selectedMod,
        selected_numbers: closingPool,
        guarantee_hits: Number(guaranteeHits),
        condition_hits: Number(conditionHits),
        max_tickets: Number(maxTickets) || 24,
        quotas: Number(quotas) || 1,
        admin_fee_pct: Number(adminFeePct) || 0,
        include_mirror: includeMirror,
        selected_trevos: selectedMod === "maismilionaria" ? selectedTrevos : null,
      });
      setClosingResult(res);
    } catch (err) {
      setStatusAlert({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  }

  function copyTicket(numbers, idx) {
    const formatted = numbers.map((n) => String(n).padStart(2, "0")).join(" - ");
    navigator.clipboard.writeText(formatted);
    setCopiedIndex(idx);
    setTimeout(() => setCopiedIndex(null), 2000);
  }

  function handleSaveAll() {
    if (!closingResult?.tickets?.length || !onSavePoolToNotebook) return;
    onSavePoolToNotebook(closingResult.tickets);
    setPoolSaved(true);
    setStatusAlert({
      type: "success",
      text: `${closingResult.tickets.length} cartões do bolão salvos em Meus Jogos & Conferência.`,
    });
  }

  const hotSet = new Set(
    Object.entries(calibration?.number_weights || {})
      .filter(([k]) => !k.includes("_") && !k.startsWith("sec"))
      .sort((a, b) => b[1] - a[1])
      .slice(0, 12)
      .map(([k]) => Number(k))
  );

  return (
    <div className="space-y-6 animate-fade-up">
      {/* Cabeçalho Editorial da Ferramenta */}
      <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4 pb-5 border-b border-slate-100">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-indigo-600">
              <Layers className="w-3.5 h-3.5" />
              Engenharia Combinatória & Bolões
            </div>
            <h2 className="text-xl font-extrabold text-slate-900 tracking-tight">
              Cercar Dezenas & Divisão de Cotas
            </h2>
            <p className="text-sm text-slate-500 max-w-2xl">
              Agrupe mais dezenas em cartões reduzidos sem redundância, calcule o rateio exato por participante e visualize a multiplicação de prêmios.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleAutoSelectTop}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-bold bg-indigo-50 text-indigo-700 border border-indigo-200/80 hover:bg-indigo-100 transition"
            >
              <Sparkles className="w-3.5 h-3.5" />
              Selecionar Melhores Dezenas
            </button>
            {closingPool.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setClosingPool([]);
                  setClosingResult(null);
                  setPoolSaved(false);
                }}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Limpar ({closingPool.length})
              </button>
            )}
          </div>
        </div>

        {/* Grade de Seleção das Dezenas */}
        <div className="pt-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-slate-700">
              Dezenas selecionadas:{" "}
              <strong className="text-indigo-700 font-extrabold tabular-nums">
                {closingPool.length}
              </strong>{" "}
              <span className="text-slate-400">(mínimo recomendado: {minRequired})</span>
            </span>
            <span className="text-slate-500">
              Borda índigo sutil indica dezenas com maior força estatística no ciclo atual.
            </span>
          </div>

          <div className="grid grid-cols-5 sm:grid-cols-10 gap-2">
            {universe.map((num) => {
              const active = closingPool.includes(num);
              const isHot = hotSet.has(num);
              return (
                <button
                  key={num}
                  type="button"
                  onClick={() => toggleNumber(num)}
                  className={`py-2.5 rounded-xl text-sm font-bold tabular-nums border transition-all ${
                    active
                      ? "bg-indigo-600 text-white border-indigo-600 shadow-xs scale-[1.02]"
                      : isHot
                      ? "bg-white text-slate-900 border-indigo-300 hover:bg-indigo-50/60"
                      : "bg-slate-50/80 text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {String(num).padStart(2, "0")}
                </button>
              );
            })}
          </div>
        </div>

        {/* Regras Específicas da Modalidade (+Milionária / Lotomania) */}
        {selectedMod === "maismilionaria" && (
          <div className="mt-5 p-4 rounded-xl bg-amber-50/70 border border-amber-200 flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="block text-xs font-bold text-amber-900">
                Trevos da Sorte (+Milionária)
              </span>
              <span className="text-xs text-amber-700">
                Escolha 2 ou mais trevos para combinar nos volantes do bolão.
              </span>
            </div>
            <div className="flex gap-2">
              {[1, 2, 3, 4, 5, 6].map((t) => {
                const active = selectedTrevos.includes(t);
                return (
                  <button
                    key={t}
                    type="button"
                    onClick={() =>
                      setSelectedTrevos(
                        active
                          ? selectedTrevos.filter((x) => x !== t)
                          : [...selectedTrevos, t].sort()
                      )
                    }
                    className={`w-9 h-9 rounded-xl text-xs font-extrabold tabular-nums border transition ${
                      active
                        ? "bg-amber-600 text-white border-amber-600"
                        : "bg-white text-amber-900 border-amber-300 hover:bg-amber-100"
                    }`}
                  >
                    T{t}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {selectedMod === "lotomania" && (
          <div className="mt-5 p-3.5 rounded-xl bg-slate-50 border border-slate-200">
            <label className="inline-flex items-center gap-2.5 text-xs font-semibold text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={includeMirror}
                onChange={(e) => setIncludeMirror(e.target.checked)}
                className="w-4 h-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Gerar Aposta-Espelho automática (cobre a faixa de 0 acertos simultaneamente)
            </label>
          </div>
        )}

        {/* Parâmetros do Fechamento e Rateio */}
        <div className="mt-6 pt-5 border-t border-slate-100 grid sm:grid-cols-2 lg:grid-cols-6 gap-3.5 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              Garantia mínima (pts)
            </label>
            <input
              type="number"
              value={guaranteeHits}
              onChange={(e) => setGuaranteeHits(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm font-bold text-slate-900 tabular-nums focus:bg-white focus:border-indigo-600 outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              Condição de acerto (pts)
            </label>
            <input
              type="number"
              value={conditionHits}
              onChange={(e) => setConditionHits(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm font-bold text-slate-900 tabular-nums focus:bg-white focus:border-indigo-600 outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              Limite de cartões
            </label>
            <input
              type="number"
              min={1}
              max={100}
              value={maxTickets}
              onChange={(e) => setMaxTickets(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm font-bold text-slate-900 tabular-nums focus:bg-white focus:border-indigo-600 outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              Quantidade de cotas
            </label>
            <input
              type="number"
              min={1}
              max={500}
              value={quotas}
              onChange={(e) => setQuotas(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm font-bold text-slate-900 tabular-nums focus:bg-white focus:border-indigo-600 outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              Taxa organizador (%)
            </label>
            <input
              type="number"
              min={0}
              max={35}
              value={adminFeePct}
              onChange={(e) => setAdminFeePct(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm font-bold text-slate-900 tabular-nums focus:bg-white focus:border-indigo-600 outline-none"
            />
          </div>

          <div>
            <button
              type="button"
              onClick={handleSimulate}
              disabled={loading}
              className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-bold shadow-xs transition inline-flex items-center justify-center gap-2"
            >
              <SlidersHorizontal className="w-4 h-4" />
              {loading ? "Calculando..." : "Simular Bolão"}
            </button>
          </div>
        </div>
      </div>

      {/* Resultados Financeiros e Cartões Gerados */}
      {closingResult && (
        <div className="space-y-5">
          {/* KPIs do Bolão */}
          {closingResult.economics && (
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Cobertura Matemática</span>
                  <ShieldCheck className="w-4 h-4 text-indigo-600" />
                </div>
                <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">
                  {closingResult.mathematical_coverage_pct}%
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Garantia alvo de {guaranteeHits} acertos
                </p>
              </div>

              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Volantes Otimizados</span>
                  <Layers className="w-4 h-4 text-slate-700" />
                </div>
                <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">
                  {closingResult.total_tickets} cartões
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Zero jogos duplicados na matriz
                </p>
              </div>

              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Custo Total do Bolão</span>
                  <TrendingUp className="w-4 h-4 text-emerald-600" />
                </div>
                <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">
                  R$ {Number(closingResult.economics.total_pool_cost).toFixed(2)}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Apostas oficiais + taxa ({adminFeePct}%)
                </p>
              </div>

              <div className="bg-indigo-600 text-white rounded-2xl p-4 shadow-xs">
                <div className="flex items-center justify-between text-xs font-semibold text-indigo-100">
                  <span>Valor por Cota ({closingResult.economics.quotas}x)</span>
                  <Users className="w-4 h-4 text-indigo-200" />
                </div>
                <div className="mt-2 text-2xl font-extrabold tabular-nums">
                  R$ {Number(closingResult.economics.price_per_quota).toFixed(2)}
                </div>
                <p className="mt-1 text-xs text-indigo-100">
                  Rateio líquido por participante
                </p>
              </div>
            </div>
          )}

          {/* Simulação de Prêmios em Cascata */}
          {closingResult.economics?.cascade_simulation?.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
                Simulação de Premiação Múltipla (Efeito Cascata)
              </div>
              <div className="divide-y divide-slate-100">
                {closingResult.economics.cascade_simulation.map((item, idx) => (
                  <div
                    key={idx}
                    className="py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm"
                  >
                    <span className="font-bold text-slate-900">{item.scenario}</span>
                    <span className="text-slate-600 font-medium">{item.breakdown}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Lista de Cartões Gerados + Ação Salvar no Caderno */}
          <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-extrabold text-slate-900">
                  Volantes Prontos para Registro ({closingResult.tickets.length})
                </h3>
                <p className="text-xs text-slate-500">
                  Salve o pacote completo no Caderno Inteligente para conferência automática após o sorteio.
                </p>
              </div>

              {onSavePoolToNotebook && (
                <button
                  type="button"
                  onClick={handleSaveAll}
                  disabled={poolSaved}
                  className={`inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-bold transition ${
                    poolSaved
                      ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                      : "bg-slate-900 hover:bg-slate-800 text-white"
                  }`}
                >
                  {poolSaved ? (
                    <>
                      <BookmarkCheck className="w-4 h-4" />
                      Bolão Salvo no Caderno
                    </>
                  ) : (
                    <>
                      <BookmarkPlus className="w-4 h-4" />
                      Salvar Todos no Caderno Inteligente
                    </>
                  )}
                </button>
              )}
            </div>

            <div className="grid md:grid-cols-2 gap-3">
              {closingResult.tickets.map((ticket, i) => (
                <div
                  key={i}
                  className="p-3.5 rounded-xl bg-slate-50/90 border border-slate-200/90 flex items-center justify-between gap-3"
                >
                  <div className="space-y-1.5">
                    <span className="block text-[11px] font-bold uppercase tracking-wide text-slate-500">
                      {ticket.label || `Cartão #${String(i + 1).padStart(2, "0")}`}
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {ticket.numbers.map((n) => (
                        <span
                          key={n}
                          className="inline-flex items-center justify-center w-7 h-7 rounded-lg bg-white border border-slate-200 text-xs font-extrabold text-slate-900 tabular-nums"
                        >
                          {String(n).padStart(2, "0")}
                        </span>
                      ))}
                    </div>
                    {ticket.secondary_numbers?.length > 0 && (
                      <div className="text-xs font-bold text-amber-700">
                        Trevos: {ticket.secondary_numbers.map((t) => `T${t}`).join(" • ")}
                      </div>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => copyTicket(ticket.numbers, i)}
                    className="shrink-0 p-2 rounded-lg bg-white border border-slate-200 text-slate-600 hover:text-indigo-600 hover:border-indigo-300 transition"
                    title="Copiar dezenas"
                  >
                    {copiedIndex === i ? (
                      <Check className="w-4 h-4 text-emerald-600" />
                    ) : (
                      <Copy className="w-4 h-4" />
                    )}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
