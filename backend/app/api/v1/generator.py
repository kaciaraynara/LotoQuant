from datetime import date, datetime, timedelta
from typing import List, Optional
import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.modalities import MODALITIES, get_frame_numbers
from app.models.lottery import DailyCalibration, DrawResult
from app.models.user import User, DailyPick, PlanTier, PLAN_LIMITS
from app.api.deps import get_current_user, check_generation_quota
from app.engine.vectorized_gen import VectorizedGenerator
from app.engine.covering_matrices import CoveringMatrixEngine
from app.engine.wheeling_service import WheelingEngine
from app.engine.syndicate_calculator import SyndicateCalculator
from pydantic import BaseModel, Field
from typing import List, Optional
from app.engine.syndicate_math import SyndicateMathEngine
from app.services.daily_pipeline import DailyPipelineService

router = APIRouter(prefix="/engine", tags=["Motor Estatístico & Gerador"])

# Dias oficiais de sorteio na Caixa (0=Seg, 1=Ter, 2=Qua, 3=Qui, 4=Sex, 5=Sáb, 6=Dom)
DRAW_WEEKDAYS = {
    "lotofacil": [0, 1, 2, 3, 4, 5],
    "quina": [0, 1, 2, 3, 4, 5],
    "supersete": [0, 2, 4],
    "lotomania": [0, 2, 4],
    "duplasena": [0, 2, 4],
    "megasena": [1, 3, 5],
    "diadesorte": [1, 3, 5],
    "timemania": [1, 3, 5],
    "maismilionaria": [2, 5],
}

WEEKDAY_NAMES_PT = [
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
]


def _next_official_draw_info(modality: str, last_draw_date: Optional[date] = None) -> dict:
    allowed = DRAW_WEEKDAYS.get(modality, [0, 1, 2, 3, 4, 5])
    base = max(date.today(), (last_draw_date + timedelta(days=1)) if last_draw_date else date.today())
    for offset in range(0, 8):
        cand = base + timedelta(days=offset)
        if cand.weekday() in allowed:
            day_name = WEEKDAY_NAMES_PT[cand.weekday()]
            return {
                "next_date": cand.strftime("%d/%m/%Y"),
                "weekday_name": day_name,
                "is_today": cand == date.today(),
                "message": f"Este sorteio será na {day_name}, dia {cand.strftime('%d/%m/%Y')} às 20h.",
            }
    return {
        "next_date": base.strftime("%d/%m/%Y"),
        "weekday_name": WEEKDAY_NAMES_PT[base.weekday()],
        "is_today": base == date.today(),
        "message": f"Este sorteio será no dia {base.strftime('%d/%m/%Y')} às 20h.",
    }


class GenerateRequest(BaseModel):
    modality: str
    quantity: int = Field(default=3, ge=1, le=30)
    bet_size: Optional[int] = None
    fixed_numbers: Optional[List[int]] = None
    excluded_numbers: Optional[List[int]] = None


class ClosingRequest(BaseModel):
    modality: str
    selected_numbers: List[int]
    guarantee_hits: int
    condition_hits: int
    max_tickets: int = Field(default=15, ge=2, le=50)


class BacktestRequest(BaseModel):
    modality: str
    numbers: List[int]


class SyndicateEvalRequest(BaseModel):
    modality: str
    estimated_jackpot: float = 5000000.0
    ticket_cost: float = 3.0
    bankroll: float = 500.0
    antipopularity_pct: float = 85.0


class PostDrawAuditRequest(BaseModel):
    modality: str
    bet_numbers: List[int]
    target_contest: Optional[int] = None
    apply_learning: bool = False


class BatchBetItem(BaseModel):
    id: str
    modality: str
    numbers: List[int]
    target_contest: Optional[int] = None


class AutoBatchCheckRequest(BaseModel):
    bets: List[BatchBetItem]
    auto_train: bool = True


def _recalibrate_modality_weights(db: Session, modality: str) -> bool:
    from datetime import datetime
    from app.core.modalities import EngineType, get_frame_numbers

    if modality not in MODALITIES:
        return False
    spec = MODALITIES[modality]
    cal = db.execute(select(DailyCalibration).where(DailyCalibration.modality == modality)).scalar_one_or_none()
    recent_rows = db.execute(
        select(DrawResult.numbers)
        .where(DrawResult.modality == modality)
        .order_by(DrawResult.contest_number.desc())
        .limit(100)
    ).scalars().all()

    if not cal or len(recent_rows) < 5:
        return False

    recent_draws = list(reversed(recent_rows))
    weights = dict(cal.number_weights or {})
    new_thresh = dict(cal.thresholds or {})

    if spec.engine_type == EngineType.COLUMN_POSITIONAL:
        for col in range(spec.cols):
            col_vals = [d[col] for d in recent_draws if len(d) > col]
            if not col_vals:
                continue
            for digit in range(10):
                freq = col_vals.count(digit) / len(col_vals)
                # Regulariza suavemente em torno de 0.50 sem superajustar ruido
                score = 0.50 + ((freq - 0.10) * 0.60)
                weights[f"{col}_{digit}"] = round(float(np.clip(score, 0.35, 0.65)), 4)
    else:
        universe = range(spec.min_number, spec.max_number + 1)
        expected_freq = spec.drawn_count / max(spec.max_number - spec.min_number + 1, 1)
        for n in universe:
            freq_hist = sum(1 for d in recent_draws if n in d) / len(recent_draws)
            # Equilibrio estatistico suave (nao usa atraso como previsao)
            score = 0.50 + ((freq_hist - expected_freq) * 0.45)
            weights[str(n)] = round(float(np.clip(score, 0.38, 0.62)), 4)

        sums = [sum(d) for d in recent_draws]
        evens = [sum(1 for x in d if x % 2 == 0) for d in recent_draws]
        frame_set = get_frame_numbers(spec)
        frames = [len(set(d) & frame_set) for d in recent_draws]
        repeats = [len(set(recent_draws[i]) & set(recent_draws[i - 1])) for i in range(1, len(recent_draws))]

        new_thresh["sum"] = [int(np.percentile(sums, 15)), int(np.percentile(sums, 85))]
        new_thresh["even"] = [int(np.percentile(evens, 15)), int(np.percentile(evens, 85))]
        if frame_set:
            new_thresh["frame"] = [int(np.percentile(frames, 15)), int(np.percentile(frames, 85))]
        if repeats:
            new_thresh["repeat"] = [int(np.percentile(repeats, 15)), int(np.percentile(repeats, 85))]

    new_thresh["last_draw"] = recent_draws[-1]
    cal.number_weights = weights
    cal.thresholds = new_thresh
    cal.calibrated_at = datetime.utcnow()
    db.commit()
    return True

def _evaluate_single_audit(db: Session, modality: str, bet_numbers: List[int], target_contest: Optional[int] = None):
    spec = MODALITIES[modality]
    latest_row = db.execute(
        select(DrawResult)
        .where(DrawResult.modality == modality)
        .order_by(DrawResult.contest_number.desc())
        .limit(1)
    ).scalar_one_or_none()

    if not latest_row:
        return None

    next_info = _next_official_draw_info(modality, latest_row.draw_date)

    # Trava inteligente: se o concurso-alvo ainda não ocorreu na Caixa, bloqueia conferência e informa a data real
    if target_contest and target_contest > latest_row.contest_number:
        return {
            "status": "PENDING",
            "contest_number": target_contest,
            "draw_date": next_info["next_date"],
            "weekday_name": next_info["weekday_name"],
            "is_today": next_info["is_today"],
            "schedule_notice": next_info["message"],
            "drawn_numbers": [],
            "bet_numbers": sorted(bet_numbers),
            "hits_count": 0,
            "is_winner": False,
            "hits": [],
            "missed_bet": [],
            "missed_drawn": [],
            "near_misses": [],
            "comparison": {"bet_sum": sum(bet_numbers), "drawn_sum": 0, "bet_even": 0, "drawn_even": 0},
            "diagnostics": [
                f"{next_info['message']} O resultado oficial ainda não foi sorteado (último concurso: #{latest_row.contest_number})."
            ],
        }

    draw_row = None
    if target_contest:
        draw_row = db.execute(
            select(DrawResult).where(
                DrawResult.modality == modality,
                DrawResult.contest_number == target_contest,
            )
        ).scalar_one_or_none()

    if not draw_row:
        draw_row = latest_row

    prev_draw_row = db.execute(
        select(DrawResult)
        .where(
            DrawResult.modality == modality,
            DrawResult.contest_number < draw_row.contest_number,
        )
        .order_by(DrawResult.contest_number.desc())
        .limit(1)
    ).scalar_one_or_none()

    drawn = sorted(draw_row.numbers)
    bet = sorted(bet_numbers)
    drawn_set = set(drawn)
    bet_set = set(bet)

    hits = sorted(list(bet_set & drawn_set))
    missed_bet = sorted(list(bet_set - drawn_set))
    missed_drawn = sorted(list(drawn_set - bet_set))
    near_misses = sorted([b for b in missed_bet if (b - 1 in missed_drawn) or (b + 1 in missed_drawn)])

    min_prize = {
        "lotofacil": 11, "megasena": 4, "quina": 2, "lotomania": 15,
        "diadesorte": 4, "timemania": 3, "duplasena": 3, "maismilionaria": 2, "supersete": 3,
    }.get(modality, 4)

    is_winner = len(hits) >= min_prize
    frame_set = get_frame_numbers(spec)

    scale = len(bet) / max(len(drawn), 1)
    bet_sum_norm = round(sum(bet) / scale)
    drawn_sum = sum(drawn)
    bet_even_norm = round(sum(1 for n in bet if n % 2 == 0) / scale)
    drawn_even = sum(1 for n in drawn if n % 2 == 0)
    bet_frame_norm = round(len(bet_set & frame_set) / scale)
    drawn_frame = len(drawn_set & frame_set)

    bet_rep = round(len(bet_set & set(prev_draw_row.numbers)) / scale) if prev_draw_row else 0
    drawn_rep = len(drawn_set & set(prev_draw_row.numbers)) if prev_draw_row else 0

    diagnostics = []
    if is_winner:
        diagnostics.append(f"BILHETE PREMIADO! Você acertou {len(hits)} dezenas no concurso #{draw_row.contest_number}.")
    else:
        missing_to_prize = min_prize - len(hits)
        diagnostics.append(f"Faltaram {missing_to_prize} acerto(s) para entrar na faixa de prêmio ({min_prize} pontos).")

    if abs(bet_sum_norm - drawn_sum) > 22:
        direction = "mais alta" if drawn_sum > bet_sum_norm else "mais baixa"
        diagnostics.append(f"Soma do sorteio ({drawn_sum}) veio {direction} que a aposta ({bet_sum_norm}).")
    if abs(bet_even_norm - drawn_even) >= 2:
        diagnostics.append(f"Pares: aposta tinha {bet_even_norm}, sorteio trouxe {drawn_even}.")
    if near_misses:
        diagnostics.append(f"Passaram raspando por 1 número: {', '.join(f'{n:02d}' for n in near_misses)}.")

    return {
        "status": "AUDITED",
        "contest_number": draw_row.contest_number,
        "draw_date": str(draw_row.draw_date),
        "weekday_name": WEEKDAY_NAMES_PT[draw_row.draw_date.weekday()] if draw_row.draw_date else "",
        "is_today": False,
        "schedule_notice": f"Concurso #{draw_row.contest_number} já sorteado em {draw_row.draw_date}.",
        "drawn_numbers": drawn,
        "bet_numbers": bet,
        "hits_count": len(hits),
        "is_winner": is_winner,
        "hits": hits,
        "missed_bet": missed_bet,
        "missed_drawn": missed_drawn,
        "near_misses": near_misses,
        "comparison": {
            "bet_sum": bet_sum_norm,
            "drawn_sum": drawn_sum,
            "bet_even": bet_even_norm,
            "drawn_even": drawn_even,
            "bet_frame": bet_frame_norm,
            "drawn_frame": drawn_frame,
            "bet_repeat": bet_rep,
            "drawn_repeat": drawn_rep,
        },
        "diagnostics": diagnostics,
    }


@router.get("/modalities")
def list_modalities():
    return [
        {
            "slug": m.slug,
            "name": m.name,
            "min_number": m.min_number,
            "max_number": m.max_number,
            "default_bet_size": m.default_bet_size,
            "draw_days": m.draw_days,
            "is_daily": len(DRAW_WEEKDAYS.get(m.slug, [])) >= 6,
        }
        for m in MODALITIES.values()
    ]


@router.get("/calibration/{modality}")
def get_calibration(modality: str, db: Session = Depends(get_db)):
    if modality not in MODALITIES:
        raise HTTPException(status_code=404, detail="Modalidade não encontrada.")
    cal = db.execute(select(DailyCalibration).where(DailyCalibration.modality == modality)).scalar_one_or_none()
    if not cal:
        raise HTTPException(status_code=404, detail="Calibração ainda não executada para esta modalidade.")

    last_draw_row = db.execute(
        select(DrawResult)
        .where(DrawResult.modality == modality)
        .order_by(DrawResult.contest_number.desc())
        .limit(1)
    ).scalar_one_or_none()

    next_info = _next_official_draw_info(modality, last_draw_row.draw_date if last_draw_row else None)

    return {
        "modality": cal.modality,
        "reference_contest": cal.reference_contest,
        "reference_date": str(last_draw_row.draw_date) if last_draw_row else None,
        "reference_numbers": last_draw_row.numbers if last_draw_row else cal.thresholds.get("last_draw", []),
        "next_draw_info": next_info,
        "is_daily": len(DRAW_WEEKDAYS.get(modality, [])) >= 6,
        "source_status": "OFICIAL_CAIXA" if (last_draw_row and last_draw_row.extra_label != "BASE_CALIBRADA") else "MODELO_CALIBRADO",
        "calibrated_at": cal.calibrated_at,
        "thresholds": cal.thresholds,
        "number_weights": cal.number_weights,
    }


@router.post("/auto-check-batch")
def auto_check_batch(body: AutoBatchCheckRequest, db: Session = Depends(get_db)):
    results = {}
    trained_modalities = set()
    for item in body.bets:
        if item.modality not in MODALITIES:
            continue
        rep = _evaluate_single_audit(db, item.modality, item.numbers, item.target_contest)
        if rep:
            if body.auto_train and rep.get("status") == "AUDITED" and item.modality not in trained_modalities:
                if _recalibrate_modality_weights(db, item.modality):
                    trained_modalities.add(item.modality)
            rep["trained"] = item.modality in trained_modalities
            results[item.id] = rep
    return {"results": results, "trained_modalities": list(trained_modalities)}


@router.post("/post-draw-audit")
def post_draw_audit(body: PostDrawAuditRequest, db: Session = Depends(get_db)):
    if body.modality not in MODALITIES:
        raise HTTPException(status_code=404, detail="Modalidade inválida.")

    rep = _evaluate_single_audit(db, body.modality, body.bet_numbers, body.target_contest)
    if not rep:
        raise HTTPException(status_code=404, detail="Nenhum resultado oficial sincronizado para conferir.")

    trained = _recalibrate_modality_weights(db, body.modality) if (body.apply_learning and rep.get("status") == "AUDITED") else False
    rep["trained"] = trained
    return rep


@router.post("/syndicate-ev")
def evaluate_syndicate_ev(body: SyndicateEvalRequest):
    if body.modality not in MODALITIES:
        raise HTTPException(status_code=404, detail="Modalidade inválida.")
    engine = SyndicateMathEngine(MODALITIES[body.modality], [])
    return engine.evaluate_ev_and_kelly(
        estimated_jackpot=body.estimated_jackpot,
        ticket_cost=body.ticket_cost,
        bankroll=body.bankroll,
        antipopularity_pct=body.antipopularity_pct,
    )


@router.get("/daily-picks")
def get_daily_picks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    picks = db.execute(select(DailyPick).where(DailyPick.pick_date == date.today())).scalars().all()
    tier = PlanTier(user.plan_tier)
    response = []
    for p in picks:
        games_visible = p.games[:1] if tier == PlanTier.FREE else p.games
        response.append({
            "modality": p.modality,
            "target_contest": p.target_contest,
            "top_pool": p.top_pool[:10] if tier == PlanTier.FREE else p.top_pool,
            "games": games_visible,
        })
    return response


@router.post("/generate")
def generate_games(
    body: GenerateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.modality not in MODALITIES:
        raise HTTPException(status_code=404, detail="Modalidade inválida.")

    check_generation_quota(user, body.modality, body.quantity, db)

    cal = db.execute(select(DailyCalibration).where(DailyCalibration.modality == body.modality)).scalar_one_or_none()
    if not cal:
        raise HTTPException(status_code=400, detail="Base ainda não calibrada.")

    draws = [
        r.numbers for r in db.execute(select(DrawResult.numbers).where(DrawResult.modality == body.modality)).all()
    ]

    spec = MODALITIES[body.modality]
    gen = VectorizedGenerator(spec, cal.thresholds, cal.number_weights, draws)
    games = gen.generate(
        quantity=body.quantity,
        bet_size=body.bet_size,
        fixed_numbers=body.fixed_numbers,
        excluded_numbers=body.excluded_numbers,
    )

    user.daily_generations_used += body.quantity
    db.commit()

    return {
        "modality": body.modality,
        "reference_contest": cal.reference_contest + 1,
        "games": games,
    }


@router.post("/closing")
def generate_closing(
    body: ClosingRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tier = PlanTier(user.plan_tier)
    rules = PLAN_LIMITS[tier]
    if not rules["allow_closing"]:
        raise HTTPException(status_code=403, detail="Fechamentos disponíveis apenas nos planos Profissional e Elite.")
    if len(body.selected_numbers) > rules["max_closing_pool"]:
        raise HTTPException(status_code=403, detail=f"Seu plano permite cercar até {rules['max_closing_pool']} dezenas.")

    cal = db.execute(select(DailyCalibration).where(DailyCalibration.modality == body.modality)).scalar_one_or_none()
    if not cal:
        raise HTTPException(status_code=400, detail="Base ainda não calibrada.")

    spec = MODALITIES[body.modality]
    engine = CoveringMatrixEngine(spec, cal.thresholds, cal.number_weights)
    return engine.build_closing(
        selected_numbers=body.selected_numbers,
        guarantee_hits=body.guarantee_hits,
        condition_hits=body.condition_hits,
        max_tickets=body.max_tickets,
    )


@router.post("/backtest")
def backtest_game(
    body: BacktestRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.modality not in MODALITIES:
        raise HTTPException(status_code=404, detail="Modalidade inválida.")
    pipeline = DailyPipelineService(db)
    return pipeline.backtest_game(body.modality, body.numbers)


class SyndicateSimulateRequest(BaseModel):
    modality: str
    selected_numbers: List[int]
    guarantee_hits: int
    condition_hits: Optional[int] = None
    max_tickets: int = Field(default=30, ge=1, le=200)
    quotas: int = Field(default=10, ge=1, le=500)
    admin_fee_pct: float = Field(default=0.0, ge=0.0, le=35.0)
    include_mirror: bool = True
    selected_trevos: Optional[List[int]] = None


@router.post("/syndicate/simulate")
def simulate_syndicate_pool(
    body: SyndicateSimulateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.modality not in MODALITIES:
        raise HTTPException(status_code=404, detail="Modalidade inválida.")

    cal = db.execute(select(DailyCalibration).where(DailyCalibration.modality == body.modality)).scalar_one_or_none()
    weights = cal.number_weights if cal else {}

    spec = MODALITIES[body.modality]
    wheel_engine = WheelingEngine(spec, weights)
    try:
        wheel_result = wheel_engine.build_wheel(
            selected_numbers=body.selected_numbers,
            guarantee_hits=body.guarantee_hits,
            condition_hits=body.condition_hits,
            max_tickets=body.max_tickets,
            include_mirror=body.include_mirror,
            selected_trevos=body.selected_trevos,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    calc = SyndicateCalculator(spec)
    economics = calc.calculate_pool_economics(
        tickets=wheel_result["tickets"],
        quotas=body.quotas,
        admin_fee_pct=body.admin_fee_pct,
    )

    return {
        **wheel_result,
        "economics": economics,
    }


REAL_ODDS_PRIMARY = {
    "lotofacil": ("1 em 3.268.760", 0.00003059),
    "diadesorte": ("1 em 2.629.575", 0.00003803),
    "supersete": ("1 em 10.000.000", 0.00001000),
    "lotomania": ("1 em 11.372.635", 0.00000879),
    "duplasena": ("1 em 15.890.700", 0.00000629),
    "quina": ("1 em 24.040.016", 0.00000416),
    "timemania": ("1 em 26.472.637", 0.00000378),
    "megasena": ("1 em 50.063.860", 0.00000200),
    "maismilionaria": ("1 em 238.360.500", 0.00000042),
}

CAIXA_URLS = {
    "lotofacil": "lotofacil",
    "megasena": "megasena",
    "quina": "quina",
    "lotomania": "lotomania",
    "duplasena": "duplasena",
    "timemania": "timemania",
    "diadesorte": "diadesorte",
    "maismilionaria": "maismilionaria",
    "supersete": "supersete",
}

@router.get("/jackpots")
def get_jackpots_overview():
    """Retorna premio estimado, status acumulado e probabilidade real de cada modalidade."""
    import urllib.request
    import json
    import ssl
    from concurrent.futures import ThreadPoolExecutor

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    def fetch_json(url, headers):
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def fetch_one(item):
        slug, path = item
        odds_label, odds_pct = REAL_ODDS_PRIMARY.get(slug, ("N/D", 0.0))
        entry = {
            "slug": slug,
            "name": MODALITIES[slug].name if slug in MODALITIES else slug,
            "odds_label": odds_label,
            "odds_pct": odds_pct,
            "contest": None,
            "draw_date": None,
            "next_draw_date": None,
            "estimated_prize": None,
            "accumulated": False,
        }
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "pt-BR,pt;q=0.9",
        }
        sources = [
            f"https://loteriascaixa-api.herokuapp.com/api/{path}/latest",
            f"https://servicebus2.caixa.gov.br/portaldeloterias/api/{path}",
        ]
        for url in sources:
            try:
                data = fetch_json(url, headers)
                entry["contest"] = data.get("concurso") or data.get("numero")
                entry["draw_date"] = data.get("data") or data.get("dataApuracao")
                entry["next_draw_date"] = data.get("dataProximoConcurso")
                entry["estimated_prize"] = data.get("valorEstimadoProximoConcurso")
                entry["accumulated"] = bool(data.get("acumulou") or data.get("acumulado"))
                entry["source"] = "mirror" if "herokuapp" in url else "caixa"
                return entry
            except Exception as e:
                entry["error"] = str(e)
        return entry

    with ThreadPoolExecutor(max_workers=5) as ex:
        items = list(ex.map(fetch_one, CAIXA_URLS.items()))
    return items