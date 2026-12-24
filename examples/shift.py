"""QE11-001. Paired changes in arm quality, including heterogeneous costs."""
from random import Random
from statistics import mean, stdev
from quality_engine.allocation import Window


def run(rep, mode, ratio=1.5):
    rng = Random(812+rep)
    bandit = Window('ab', None if mode == 'lifetime' else 40, density=mode=="density")
    choices = []
    regret = lost = found = work = 0
    for t in range(120):
        rates = (.85,.2) if t<60 else (.1,.8)
        costs = (1,ratio)
        arm = 'ab'[t%2] if mode=='equal' else bandit.choose()
        k = 'ab'.index(arm)
        chances = [int(rng.random()<p) for p in rates]
        reward = chances[k]
        bandit.update(arm, reward, 1 if mode=='no_cost' else costs[k])
        choices.append(arm)
        regret += max(p/c for p,c in zip(rates,costs))*costs[k]-rates[k]
        lost += int(max(chances) and not reward)
        found += reward
        work += costs[k]
    # First five-pull window dominated by b, measured at the end of that window.
    delay = next((j-60 for j in range(65,121) if choices[j-5:j].count('b')>=4), None)
    return dict(delay=delay, regret=regret, missed=lost, hits=found,
                a_share=choices.count('a')/120, work=work)


def main(ratio):
    print("ratio",ratio)
    policies = ('equal','lifetime','no_cost','window','density')
    trials = {p:[run(i,p,ratio) for i in range(150)] for p in policies}
    for p, rows in trials.items():
        metrics = {k:round(mean(x[k] for x in rows if x[k] is not None),4)
                   if any(x[k] is not None for x in rows) else None for k in rows[0]}
        differences = [a['regret']-b['regret'] for a,b in zip(rows,trials['lifetime'])]
        print(p,metrics,'no switch',sum(x['delay'] is None for x in rows),
              'regret vs lifetime',round(mean(differences),3),
              '+/-',round(1.96*stdev(differences)/len(rows)**.5,3))


if __name__ == '__main__':
    main(1.5)
    main(4)
