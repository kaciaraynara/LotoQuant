from itertools import combinations
from math import comb
from typing import Dict, List
import numpy as np
from app.core.modalities import ModalitySpec
from app.engine.scorer import AdherenceScorer
from app.engine.syndicate_math import SyndicateMathEngine

TICKET_PRICES = {
    "lotofacil": 3.0,
    "megasena": 5.0,
    "quina": 2.5,
    "lotomania": 3.0,
    "duplasena": 2.5,
    "timemania": 3.5,
    "diadesorte": 2.5,
    "maismilionaria": 6.0,
    "supersete": 2.5,
}

MIN_PRIZE_HITS = {
    "lotofacil": 11,
    "megasena": 4,
    "quina": 2,
    "lotomania": 15,
    "duplasena": 3,
    "timemania": 3,
    "diadesorte": 4,
    "maismilionaria": 2,
    "supersete": 3,
}

# Valores fixos ou médios típicos das faixas secundárias para estimativa de retorno em cascata
TYPICAL_TIER_PRIZES = {
    "lotofacil": {11: 6.0, 12: 12.0, 13: 30.0, 14: 1500.0},
    "megasena": {4: 900.0, 5: 45000.0},
    "quina": {2: 3.5, 3: 110.0, 4: 7500.0},
    "lotomania": {15: 10.0, 16: 40.0, 17: 250.0, 18: 1800.0, 19: 15000.0},
    "duplasena": {3: 2.5, 4: 70.0, 5: 3500.0},
    "timemania": {3: 3.5, 4: 10.5, 5: 1200.0},
    "diadesorte": {4: 5.0, 5: 25.0, 6: 2000.0},
    "maismilionaria": {2: 6.0, 3: 24.0, 4: 120.0},
    "supersete": {3: 5.0, 4: 50.0, 5: 900.0},
}


class CoveringMatrixEngine:
    """
    Constrói fechamentos combinatórios reduzidos (Covering Designs):
    Dado um conjunto selecionado de N dezenas fortes, encontra o menor subconjunto
    de volantes equilibrados (com anti-rateio) que garante pelo menos `guarantee_hits`
    acertos caso `condition_hits` dezenas sorteadas estejam dentro do grupo escolhido,
    e simula a premiação em cascata nas faixas secundárias.
    """

    def __init__(self, spec: ModalitySpec, thresholds: Dict, weights: Dict[str, float]):
        self.spec = spec
        self.thresholds = thresholds
        self.weights = weights
        self.scorer = AdherenceScorer(spec, thresholds, weights)
        self.syndicate = SyndicateMathEngine(spec, [])

    def _sample_subsets(self, pool: List[int], k: int, cap: int, seed: int = 42) -> List[tuple]:
        total = comb(len(pool), k)
        if total <= cap:
            return list(combinations(pool, k))
        rng = np.random.default_rng(seed)
        pool_arr = np.array(pool, dtype=np.int32)
        seen = set()
        result = []
        attempts = 0
        max_attempts = cap * 6
        while len(result) < cap and attempts < max_attempts:
            attempts += 1
            pick = tuple(sorted(int(x) for x in rng.choice(pool_arr, size=k, replace=False)))
            if pick not in seen:
                seen.add(pick)
                result.append(pick)
        return result

    def build_closing(
        self,
        selected_numbers: List[int],
        guarantee_hits: int,
        condition_hits: int,
        max_tickets: int = 30,
    ) -> Dict:
        pool = sorted(list(set(selected_numbers)))
        bet_size = self.spec.default_bet_size

        if len(pool) <= bet_size:
            raise ValueError(f"Selecione mais de {bet_size} dezenas para montar um fechamento.")
        if len(pool) > 22:
            raise ValueError("Limite máximo de 22 dezenas para fechamento em tempo real.")

        cond = min(max(condition_hits, 1), len(pool))
        guar = min(max(guarantee_hits, 1), cond, bet_size)

        target_scenarios = self._sample_subsets(pool, cond, cap=3000, seed=42)
        candidate_tickets = self._sample_subsets(pool, bet_size, cap=4000, seed=99)

        scored_candidates = []
        for ticket in candidate_tickets:
            t_list = list(ticket)
            adherence = self.scorer.score_bet(t_list)
            antipop = self.syndicate.antipopularity_score(t_list)["score"]
            quality = round((0.55 * adherence) + (0.45 * antipop), 1)
            scored_candidates.append((ticket, adherence, antipop, quality))

        scored_candidates.sort(key=lambda x: (x[3], x[2]), reverse=True)

        scenarios_arr = np.array(target_scenarios, dtype=np.int32)
        uncovered_mask = np.ones(len(scenarios_arr), dtype=bool)
        chosen_tickets: List[Dict] = []

        for ticket, adherence, antipop, quality in scored_candidates:
            if not uncovered_mask.any() or len(chosen_tickets) >= max_tickets:
                break

            active_scenarios = scenarios_arr[uncovered_mask]
            matches = np.isin(active_scenarios, ticket).sum(axis=1)
            covered_now = matches >= guar

            if covered_now.sum() > 0:
                chosen_tickets.append({
                    "numbers": [int(n) for n in ticket],
                    "adherence_score": adherence,
                    "antipopularity_pct": antipop,
                    "quality_score": quality,
                })
                active_indices = np.where(uncovered_mask)[0]
                uncovered_mask[active_indices[covered_now]] = False

        coverage_pct = round(100.0 * (1.0 - (uncovered_mask.sum() / max(len(scenarios_arr), 1))), 2)

        # Simulação de premiação em cascata nos cenários em que condition_hits caem no grupo
        cascade_summary: List[Dict] = []
        estimated_cascade_return = 0.0
        min_hit = MIN_PRIZE_HITS.get(self.spec.slug, max(1, guar - 2))
        tier_prizes = TYPICAL_TIER_PRIZES.get(self.spec.slug, {})

        if chosen_tickets and len(scenarios_arr) > 0:
            hits_matrix = np.zeros((len(scenarios_arr), len(chosen_tickets)), dtype=np.int16)
            for t_idx, t_obj in enumerate(chosen_tickets):
                hits_matrix[:, t_idx] = np.isin(scenarios_arr, t_obj["numbers"]).sum(axis=1)

            max_possible_hit = min(cond, bet_size)
            for h in range(min_hit, max_possible_hit + 1):
                counts = (hits_matrix == h).sum(axis=1)
                if counts.max() > 0:
                    avg_tickets = round(float(counts.mean()), 2)
                    max_t = int(counts.max())
                    min_t = int(counts.min())
                    unit_prize = float(tier_prizes.get(h, 0.0))
                    estimated_cascade_return += avg_tickets * unit_prize
                    cascade_summary.append({
                        "hits": h,
                        "label": f"{h} pontos",
                        "avg_tickets": avg_tickets,
                        "min_tickets": min_t,
                        "max_tickets": max_t,
                        "est_unit_prize": unit_prize,
                    })

        unit_price = float(TICKET_PRICES.get(self.spec.slug, 3.0))
        total_cost = round(len(chosen_tickets) * unit_price, 2)

        return {
            "modality": self.spec.slug,
            "pool_size": len(pool),
            "selected_pool": pool,
            "guarantee": f"{guar} pontos se acertar {cond} dezenas no grupo",
            "total_tickets": len(chosen_tickets),
            "unit_price": unit_price,
            "total_cost": total_cost,
            "mathematical_coverage_pct": coverage_pct,
            "cascade_summary": cascade_summary,
            "estimated_cascade_return": round(estimated_cascade_return, 2),
            "tickets": chosen_tickets,
        }