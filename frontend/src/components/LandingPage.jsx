import { useState } from "react";
import {
  Eye,
  EyeOff,
  ShieldCheck,
  TrendingUp,
  Layers,
  CheckCircle2,
  ArrowRight,
  Lock,
  Sparkles,
} from "lucide-react";
import { api } from "../services/api";

export default function LandingPage({ onAuthSuccess }) {
  const [authMode, setAuthMode] = useState("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg("");
    setLoading(true);

    try {
      const cleanEmail = email.trim().toLowerCase();
      if (authMode === "register") {
        await api.register(fullName.trim() || "Apostador LotoQuant", cleanEmail, password);
      }
      const loginRes = await api.login(cleanEmail, password);
      if (loginRes?.access_token) {
        localStorage.setItem("lotoquant_token", loginRes.access_token);
      }
      if (onAuthSuccess) {
        await onAuthSuccess();
      }
    } catch (err) {
      setErrorMsg(err.message || "Não foi possível validar suas credenciais.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      {/* Cabeçalho Superior Limpo */}
      <header className="bg-white border-b border-slate-200/80 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-indigo-600 text-white font-extrabold text-sm flex items-center justify-center shadow-xs">
              LQ
            </div>
            <div>
              <span className="font-extrabold text-lg tracking-tight text-slate-900">
                LotoQuant
              </span>
              <span className="hidden sm:inline-block ml-2 text-[11px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-md bg-indigo-50 text-indigo-700">
                Inteligência Combinatória
              </span>
            </div>
          </div>

          <a
            href="#acesso"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold transition"
          >
            Acessar Painel
            <ArrowRight className="w-3.5 h-3.5" />
          </a>
        </div>
      </header>

      {/* Seção Principal: Proposta de Valor + Card de Acesso */}
      <main id="acesso" className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-12 lg:py-16">
        <div className="grid lg:grid-cols-12 gap-10 lg:gap-12 items-center">
          {/* Coluna Editorial Esquerda */}
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white border border-slate-200 text-xs font-bold text-indigo-700 shadow-2xs">
              <Sparkles className="w-3.5 h-3.5" />
              Cobertura completa para as 9 Loterias Oficiais da Caixa
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-extrabold text-slate-900 tracking-tight leading-[1.15]">
              Engenharia combinatória e gestão de bolões com precisão estatística.
            </h1>

            <p className="text-base text-slate-600 leading-relaxed max-w-2xl">
              Elimine apostas redundantes, calibre matrizes com base no histórico oficial dos concursos e organize bolões profissionais com cálculo exato de cotas e cascata de prêmios.
            </p>

            <div className="grid sm:grid-cols-3 gap-4 pt-2">
              <div className="bg-white border border-slate-200/90 rounded-2xl p-4 space-y-1.5">
                <Layers className="w-5 h-5 text-indigo-600" />
                <h3 className="text-sm font-extrabold text-slate-900">Fechamentos Reais</h3>
                <p className="text-xs text-slate-500 leading-relaxed">
                  Matrizes otimizadas sem jogos repetidos e com garantia matemática configurável.
                </p>
              </div>

              <div className="bg-white border border-slate-200/90 rounded-2xl p-4 space-y-1.5">
                <TrendingUp className="w-5 h-5 text-emerald-600" />
                <h3 className="text-sm font-extrabold text-slate-900">Rateio & Cascata</h3>
                <p className="text-xs text-slate-500 leading-relaxed">
                  Simulação instantânea do valor por cota, taxa de organização e prêmios múltiplos.
                </p>
              </div>

              <div className="bg-white border border-slate-200/90 rounded-2xl p-4 space-y-1.5">
                <ShieldCheck className="w-5 h-5 text-slate-800" />
                <h3 className="text-sm font-extrabold text-slate-900">Conferência Direta</h3>
                <p className="text-xs text-slate-500 leading-relaxed">
                  Sincronização automática com os concursos oficiais e auditoria pós-sorteio.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-2 text-xs font-semibold text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                Lotofácil, Mega-Sena e Quina
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                Lotomania com Espelho Automático
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                +Milionária, Super Sete e mais
              </span>
            </div>
          </div>

          {/* Coluna de Autenticação Direita */}
          <div className="lg:col-span-5">
            <div className="bg-white border border-slate-200 rounded-3xl p-6 sm:p-8 shadow-sm space-y-6">
              <div className="space-y-1">
                <h2 className="text-xl font-extrabold text-slate-900">
                  {authMode === "login" ? "Entrar na sua conta" : "Criar nova conta"}
                </h2>
                <p className="text-xs text-slate-500">
                  {authMode === "login"
                    ? "Acesse seus jogos salvos, matrizes e simulador de bolões."
                    : "Comece gratuitamente e libere recursos avançados quando precisar."}
                </p>
              </div>

              {/* Seletor Login / Cadastro */}
              <div className="grid grid-cols-2 p-1 rounded-xl bg-slate-100 text-xs font-bold">
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode("login");
                    setErrorMsg("");
                  }}
                  className={`py-2 rounded-lg transition ${
                    authMode === "login"
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Já tenho conta
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode("register");
                    setErrorMsg("");
                  }}
                  className={`py-2 rounded-lg transition ${
                    authMode === "register"
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Criar conta
                </button>
              </div>

              {errorMsg && (
                <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">
                  {errorMsg}
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                {authMode === "register" && (
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Nome completo
                    </label>
                    <input
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Ex.: Raynara Fonteles"
                      className="w-full px-3.5 py-2.5 rounded-xl bg-white border border-slate-300 text-sm text-slate-900 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-600/15 transition"
                    />
                  </div>
                )}

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    E-mail
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="seuemail@dominio.com"
                    className="w-full px-3.5 py-2.5 rounded-xl bg-white border border-slate-300 text-sm text-slate-900 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-600/15 transition"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Senha
                  </label>
                  <div className="relative">
                    <input
                      type={showPassword ? "text" : "password"}
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Digite sua senha"
                      className="w-full pl-3.5 pr-11 py-2.5 rounded-xl bg-white border border-slate-300 text-sm text-slate-900 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-600/15 transition"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Ocultar senha" : "Mostrar senha"}
                      className="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-700 transition"
                    >
                      {showPassword ? (
                        <EyeOff className="w-4 h-4" />
                      ) : (
                        <Eye className="w-4 h-4" />
                      )}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-bold text-sm shadow-xs transition"
                >
                  {loading
                    ? "Validando acesso..."
                    : authMode === "login"
                    ? "Entrar no Painel"
                    : "Criar Conta e Entrar"}
                </button>
              </form>

              <div className="pt-2 border-t border-slate-100 flex items-center justify-center gap-2 text-[11px] font-medium text-slate-400">
                <Lock className="w-3.5 h-3.5" />
                Sessão protegida com autenticação JWT
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
