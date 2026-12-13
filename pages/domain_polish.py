"""Set subtitle + description on the Mining domain and its 4 subdomains (no create/delete).

Usage: python pages/domain_polish.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

D = {
    "Mining": ("Westmarra Iron: mine to ship, end to end",
               "The Westmarra Iron value chain (fictional, synthetic data): four mine sites, four plants, a 412 km single-track railway and Port Calder, "
               "selling five products to five steel mills.\n\n"
               "In this domain:\n- Value chain and planning: the 24h Integrated Operations Plans (PDFs in Drive and the iop_documents volume), Plan Compliance and Plan Bias, "
               "and the cross-stage mv_value_chain_daily metric view with the daily Supply Chain Bottleneck.\n- Products, conventions and optimisation: Product Specification, "
               "Wet vs Dry Tonnes, Scenario & What-If Analysis.\n- Genie Agent: Westmarra · Integrated Planning (24h IOP).\n\n"
               "Start with the Page 'Westmarra Iron Value Chain'. Subdomains: Geology, Mining Operations, Processing, Supply Chain."),
    "Mining/Geology": ("Orebodies, block model, grade control and reconciliation",
                       "Ore types, deleterious elements (Fe, SiO2, Al2O3, P, LOI), the block model, grade control sampling and monthly grade reconciliation (F1, F2, F3).\n\n"
                       "Metric view: mv_grade_reconciliation. Genie Agent: Westmarra · Geology & Grade Reconciliation. Start with the Page 'Geology & Resource Overview'."),
    "Mining/Mining Operations": ("Pits, fleet, ROM production and delays",
                                 "Six pits at Kurra Downs, Mt Tallis, Bindarra and Yelgan Creek: shift production against plan, waste and strip ratio, dig blocks, fleet availability and delay codes.\n\n"
                                 "Metric views: mv_mine_production, mv_fleet_delays. Genie Agent: Westmarra · Mine Operations. Start with the Page 'Mining Operations Overview'."),
    "Mining/Processing": ("Plants, product stockpiles and train load-out",
                          "Crush-and-screen plants, the Bindarra wet beneficiation plant, plant downtime (planned, breakdown, blocked, starved), mine product stockpiles and the train load-outs.\n\n"
                          "Metric views: mv_plant_performance, mv_train_loadout. Genie Agent: Westmarra · Processing & Load-Out. Start with the Page 'Processing Overview'."),
    "Mining/Supply Chain": ("Rail, Port Calder, blending, shipping and customers",
                            "The Westmarra Railway (rakes, cycles, delays, possessions, crews), rail schedule scenarios, Port Calder (car dumpers, stockyard, Blend Recipes, berths), "
                            "shipping (laytime, demurrage), cargo quality and value, Sales Contracts and the five customers.\n\n"
                            "Metric views: mv_rail_performance, mv_rail_delays, mv_rail_scenarios, mv_port_unload, mv_stockyard_cover, mv_blend_quality, mv_shipping_performance, "
                            "mv_cargo_quality_value, mv_product_options. Functions: fn_blend_options, fn_rail_capacity_whatif. Genie Agents: Rail Network, Port & Blending, Shipping & Marketing. "
                            "Start with the Pages 'Rail Network Overview', 'Port Calder Overview' and 'Shipping & Marketing Overview'."),
}


def main():
    w = WorkspaceClient(profile=C.PROFILE)
    for key, (sub, desc) in D.items():
        did = C.SUBDOMAINS[key]
        w.api_client.do("PATCH", f"/api/2.0/domains/{did}", body={"subtitle": sub, "description": desc}, query={"update_mask": "subtitle,description"})
        print("updated", key)


if __name__ == "__main__":
    main()
