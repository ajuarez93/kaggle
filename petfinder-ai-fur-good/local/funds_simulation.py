"""PawTrust · Monte Carlo simulation of the monthly funds that reach clinics per 1,000 monthly active users.

Pure numpy, seeded, CPU. The same file is written into the v5 Kaggle notebook (`%%writefile funds_simulation.py`) and
run there, so the notebook and `artifacts/funds_simulation.json` come from one source.

Every input is an assumption and is listed in ASSUMPTIONS with its source; nothing here is a measurement of real
donors. The operating cost is the list-price estimate of backend/README.md (about 0.20 USD per month per 1,000
monthly users), converted at an assumed 4.5 MYR per USD.

Usage:  python3 local/funds_simulation.py [out_json] [out_png]
"""
import json
import math
import sys

import numpy as np

ASSUMPTIONS = {
    'monthly_active_users': 1000,
    'conversion_rate': {'dist': 'uniform', 'low': 0.02, 'high': 0.04,
                        'note': 'share of monthly active users who make one donation in the month; drawn once per run'},
    'ticket_myr': {'dist': 'lognormal', 'median': round(math.sqrt(30 * 60), 2), 'sigma': 0.25, 'clip': [30, 60],
                   'note': 'one donation in MYR; median = geometric mean of 30 and 60; clipped to the 30-60 band'},
    'appeals_per_month': {'value': 150,
                          'source': 'backend/README.md cost assumptions: 150 rescuers per 1,000 monthly users'},
    'verified_share': {'value': round(17 / 60, 4),
                       'source': 'artifacts/scenarios.json: 17 of the 60 labelled scenario appeals have status verified; '
                                 'the number of verified appeals per run is Binomial(150, 17/60)'},
    'allocation': 'each donation goes to one active appeal drawn uniformly at random',
    'sponsor_match': {'rate': 0.5, 'cap_per_appeal_myr': 1000,
                      'note': 'the sponsor matches 50% of the donations of an appeal with status verified, up to RM 1,000 '
                              'per appeal per month; appeals in review or blocked get no match'},
    'operating_cost_usd_month': {'value': 0.20,
                                 'source': 'backend/README.md, list prices for 1,000 monthly users (about 0.30 USD once the '
                                           '12-month API Gateway free tier ends); the real December 2026 bill is below 0.01 USD'},
    'myr_per_usd': {'value': 4.5, 'note': 'assumed exchange rate, not a quote'},
    'not_modelled': ['payment processing fees', 'tips', 'refunds', 'repeat donors within the month', 'seasonality'],
    'runs': 10000,
    'seed': 2027,
}


def simulate(a=ASSUMPTIONS):
    """Runs the simulation and returns a dict with per-run arrays and summary numbers."""
    rng = np.random.default_rng(a['seed'])
    R, U = a['runs'], a['monthly_active_users']
    conv = rng.uniform(a['conversion_rate']['low'], a['conversion_rate']['high'], R)
    donors = rng.binomial(U, conv)                                   # donations per run
    n_app = a['appeals_per_month']['value']
    n_ver = rng.binomial(n_app, a['verified_share']['value'], R)       # verified appeals per run
    total = int(donors.sum())
    run_id = np.repeat(np.arange(R), donors)
    t = a['ticket_myr']
    tickets = rng.lognormal(math.log(t['median']), t['sigma'], total)
    tickets = np.clip(tickets, t['clip'][0], t['clip'][1])
    appeal = rng.integers(0, n_app, total)                            # uniform allocation to one appeal
    donations = np.bincount(run_id, weights=tickets, minlength=R)
    # per (run, appeal) donations, then the match on verified appeals only (appeal index < n_ver of that run)
    key = run_id * n_app + appeal
    per_appeal = np.bincount(key, weights=tickets, minlength=R * n_app).reshape(R, n_app)
    verified_mask = np.arange(n_app)[None, :] < n_ver[:, None]
    sm = a['sponsor_match']
    match_per_appeal = np.minimum(sm['rate'] * per_appeal, sm['cap_per_appeal_myr']) * verified_mask
    match = match_per_appeal.sum(1)
    cap_binding = (match_per_appeal >= sm['cap_per_appeal_myr']).any(1)
    funds = donations + match
    cost_myr = a['operating_cost_usd_month']['value'] * a['myr_per_usd']['value']

    def band(x):
        return {'median': float(np.median(x)), 'p05': float(np.percentile(x, 5)), 'p95': float(np.percentile(x, 95)),
                'mean': float(np.mean(x))}
    out = {
        'assumptions': a,
        'donors_per_month': band(donors),
        'donations_myr': band(donations),
        'sponsor_match_myr': band(match),
        'funds_to_clinics_myr': band(funds),
        'verified_appeals': band(n_ver),
        'share_of_runs_where_a_cap_binds': float(cap_binding.mean()),
        'operating_cost_myr_month': cost_myr,
        'funds_over_operating_cost': band(funds / cost_myr),
        'ticket_myr_observed': band(tickets),
        '_arrays': {'funds': funds, 'donations': donations, 'match': match},
    }
    return out


def chart(res, path):
    """One chart: distribution of monthly funds to clinics with the median and the 5-95% band."""
    import matplotlib
    import matplotlib.pyplot as plt
    plt.rcParams.update({'figure.facecolor': 'white', 'axes.facecolor': 'white', 'savefig.facecolor': 'white',
                         'text.color': '#1f1f1f', 'axes.labelcolor': '#1f1f1f', 'xtick.color': '#1f1f1f',
                         'ytick.color': '#1f1f1f', 'axes.edgecolor': '#444444', 'axes.titleweight': 'bold',
                         'axes.grid': True, 'grid.color': '#dddddd', 'grid.linewidth': 0.6, 'figure.dpi': 110})
    f = res['_arrays']['funds']; b = res['funds_to_clinics_myr']
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.hist(f, bins=60, color='#0F6E56', alpha=0.75, label='funds to clinics (donations + sponsor match)')
    ax.hist(res['_arrays']['donations'], bins=60, histtype='step', lw=1.8, color='#27548A', label='donations only')
    ax.axvspan(b['p05'], b['p95'], color='#9A6700', alpha=0.12, label='5-95% band')
    ax.axvline(b['median'], color='#B3261E', ls='--', lw=1.5, label=f"median RM {b['median']:,.0f}")
    ax.set_xlabel('monthly funds to clinics per 1,000 monthly active users (MYR)'); ax.set_ylabel('runs (of 10,000)')
    ax.set_title('Monte Carlo: funds to clinics per month, 10,000 runs')
    ax.text(0.99, 0.97, f"operating cost RM {res['operating_cost_myr_month']:.2f}/month (list price)\n"
                        f"funds / cost: median {res['funds_over_operating_cost']['median']:,.0f}x",
            transform=ax.transAxes, ha='right', va='top', fontsize=9,
            bbox=dict(facecolor='white', edgecolor='#cccccc'))
    ax.legend(fontsize=9, loc='upper left'); fig.tight_layout()
    if path:
        fig.savefig(path, dpi=120)
    return fig


def to_json(res):
    return {k: v for k, v in res.items() if not k.startswith('_')}


def print_assumptions(a=ASSUMPTIONS):
    print('Assumptions (all of them; none is a measurement of real donors):')
    for k, v in a.items():
        print(f'  {k}: {json.dumps(v, ensure_ascii=False)}')


if __name__ == '__main__':
    out_json = sys.argv[1] if len(sys.argv) > 1 else 'funds_simulation.json'
    out_png = sys.argv[2] if len(sys.argv) > 2 else 'funds_simulation.png'
    print_assumptions()
    res = simulate()
    json.dump(to_json(res), open(out_json, 'w'), indent=1, ensure_ascii=False)
    chart(res, out_png)
    f, r = res['funds_to_clinics_myr'], res['funds_over_operating_cost']
    print(f"donors per month: median {res['donors_per_month']['median']:.0f} "
          f"({res['donors_per_month']['p05']:.0f}-{res['donors_per_month']['p95']:.0f})")
    print(f"donations: median RM {res['donations_myr']['median']:,.0f}; sponsor match: median RM {res['sponsor_match_myr']['median']:,.0f}")
    print(f"funds to clinics: median RM {f['median']:,.0f}, 5-95% band RM {f['p05']:,.0f} - RM {f['p95']:,.0f}")
    print(f"operating cost RM {res['operating_cost_myr_month']:.2f}/month -> funds / cost median {r['median']:,.0f}x "
          f"({r['p05']:,.0f}x - {r['p95']:,.0f}x); a cap binds in {100 * res['share_of_runs_where_a_cap_binds']:.1f}% of runs")
    print('written', out_json, out_png)
