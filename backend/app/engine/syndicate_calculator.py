from math import comb
from typing import Dict, List
from app.core.modalities import ModalitySpec


# Tabela oficial de preços base (aposta simples) e faixas de premiação
BASE_TICKET_PRICES: Dict[str, float] = {
    "lotofacil": 3.00,
    "megasena": 5.00,
    "quina": 2.50,
    "lotomania": 3.00,
    "duplasena": 2.50,
    "timemania": 3.50,
    "diadesorte": 2.50,
    "supersete": 2.50,
    "maismilionaria": 6.00,
}

PRIZE_TIERS_BY_MODALITY: Dict[str, List[int]] = {
    "lotofacil": [15, 14, 13, 12, 11],
    "megasena": [6, 5, 4],
    "quina": [5, 4, 3, 2],
    "lotomania": [20, 19, 18, 17, 16, 15, 0],
    "duplasena": [6, 5, 4, 3],
    "timemania": [7, 6, 5, 4, 3],
    "diadesorte": [7, 6, 5, 4],
    "supersete": [7, 6, 5, 4, 3],
    "maismilionaria": [6, 5, 4, 3, 2],
}


class SyndicateCalculator:
    """
    Calcula o custo total do bolão, divisão por cotas e a tabela de
    multiplicação de prêmios (cascata de prêmios simultâneos).
    """

    def __init__(self, spec: ModalitySpec):
        self.spec = spec

    def calculate_pool_economics(
        self,
        tickets: List[Dict],
        quotas: int = 10,
        admin_fee_pct: float = 0.0,
        custom_ticket_price: float = 0.0,
    ) -> Dict:
        unit_price = custom_ticket_price or BASE_TICKET_PRICES.get(self.spec.slug, 3.0)
        total_simple_equivalents = 0

        for t in tickets:
            n_marks = len(t.get("numbers", []))
            if self.spec.slug in ("lotomania", "timemania", "supersete"):
                total_simple_equivalents += 1
            else:
                total_simple_equivalents += comb(n_marks, self.spec.default_bet_size)

        base_cost = round(total_simple_equivalents * unit_price, 2)
        total_with_fee = round(base_cost * (1.0 + (admin_fee_pct / 100.0)), 2)
        safe_quotas = max(1, quotas)
        quota_price = round(total_with_fee / safe_quotas, 2)

        return {
            "modality": self.spec.slug,
            "total_tickets": len(tickets),
            "equivalent_simple_bets": total_simple_equivalents,
            "unit_price": unit_price,
            "base_cost": base_cost,
            "admin_fee_pct": admin_fee_pct,
            "total_pool_cost": total_with_fee,
            "quotas": safe_quotas,
            "price_per_quota": quota_price,
            "cascade_simulation": self._simulate_prize_cascade(tickets),
        }

    def _simulate_prize_cascade(self, tickets: List[Dict]) -> List[Dict]:
        """
        Simula quantos prêmios simultâneos o bolão fatura caso as dezenas
        sorteadas caiam dentro dos volantes gerados (efeito multiplicador).
        """
        tiers = PRIZE_TIERS_BY_MODALITY.get(self.spec.slug, [])
        if not tiers or not tickets:
            return []

        # Pega o primeiro cartão como referência de marcação (simples ou múltiplo)
        marks = len(tickets[0].get("numbers", []))
        drawn = self.spec.drawn_count
        num_tickets = len(tickets)

        if self.spec.slug in ("lotomania", "timemania", "supersete"):
            return [
                {
                    "scenario": f"Acerto máximo ({tiers[0]} pontos)",
                    "breakdown": f"1x Prêmio Principal + prêmios secundários nos demais {max(0, num_tickets - 1)} cartões do grupo",
                }
            ]

        # Se for volante múltiplo (ex: 18 dezenas na Lotofácil ou 9 na Mega-Sena)
        bet_size = self.spec.default_bet_size
        if marks > bet_size:
            top_tier = tiers[0]
            details = []
            for h in tiers:
                if h <= drawn and (marks - drawn) >= (bet_size - h):
                    count = comb(drawn, h) * comb(marks - drawn, bet_size - h)
                    if count > 0:
                        details.append(f"{count}x de {h} pts")
            return [
                {
                    "scenario": f"Acertando {top_tier} pontos no volante múltiplo de {marks} dezenas",
                    "breakdown": " + ".join(details),
                }
            ]

        # Para matriz de cartões simples (desdobramento)
        return [
            {
                "scenario": f"Prêmio Principal ({tiers[0]} pts) em 1 cartão da matriz",
                "breakdown": f"1x de {tiers[0]} pts + múltiplas premiações de {tiers[1]} e {tiers[-1]} pts nos cartões vizinhos da matriz",
            }
        ]
