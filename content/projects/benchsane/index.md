+++
title = "benchsane"
description = "Benchmark regression checks for CI that compare old and new code on the same machine, with a published false-alarm rate."
weight = 1
aliases = []
[params]
tags_line = "Python · statistics · GitHub Actions"
status = "Nov 2026 – Present"
+++

**Nov 2026 - Present**

[GitHub repository](https://github.com/RyanJHamby/benchsane) · [PyPI](https://pypi.org/project/benchsane/) · [Method](https://github.com/RyanJHamby/benchsane/blob/v0.3.0/docs/METHODOLOGY.md)

benchsane tells you whether a pull request made your benchmarks slower. It runs the old and new code in the same CI job, taking turns, and flags a benchmark only when an exact statistical test says the difference is unlikely to be noise.

## The problem

A common way to catch slowdowns in CI is to store each benchmark result and alert when the next one is some percentage worse. On shared runners, the two results often come from different machines. In four calibration runs on GitHub's `ubuntu-latest` runners, an alert set at 110% fired on 32.5%, 20.5%, 38.1% and 35.5% of comparisons where nothing had changed.

## What I measured

I ran identical code against itself, and against a copy made 10% slower on purpose, across ten jobs per runner type in each run. Then I counted how often each rule raised a false alarm and how often it caught the real slowdown.

<figure class="chart">
<p class="chart-title">Timing both versions in one job caught more slowdowns than any threshold on a stored result</p>
<p class="chart-sub">Share of real 10% slowdowns caught, by <span class="key key-b">● threshold on a stored result</span>, <span class="key key-c">▲ same job, over 105%</span> and <span class="key key-a">■ same job, benchsane</span>. Top left is best.</p>
{{< inline-svg "figure.svg" >}}
<figcaption>GitHub-hosted <code>ubuntu-latest</code>, one CPU-bound Python loop. One mark per rule for each of four runs in December 2026: <a href="https://github.com/RyanJHamby/benchsane/actions/runs/48699042389">1</a>, <a href="https://github.com/RyanJHamby/benchsane/actions/runs/49049675601">2</a>, <a href="https://github.com/RyanJHamby/benchsane/actions/runs/49289597850">3</a>, <a href="https://github.com/RyanJHamby/benchsane/actions/runs/49453479783">4</a>. Ten jobs per run. Only alerts in the slower direction count. <a href="https://github.com/RyanJHamby/RyanJHamby.github.io/blob/main/drafts/benchsane-project-page/compare_rules.log">All values</a> and <a href="https://github.com/RyanJHamby/RyanJHamby.github.io/blob/main/drafts/benchsane-project-page/compare_rules.py">script</a>.</figcaption>
</figure>

Most of the gain comes from putting both versions in the same job. It does not come from benchsane's statistics. On Linux, a rule anyone can write in a few lines did better than benchsane: run each version 10 times and alert if the new median is over 105% of the old one.

| Same job, 10 runs each | False alarms | 10% slowdowns caught |
|---|---:|---:|
| `ubuntu-latest`, over 105% | 2.2% | 94.3% |
| `ubuntu-latest`, benchsane | 1.1% | 75.5% |
| `ubuntu-24.04-arm`, over 105% | 1.5% | 95.9% |
| `ubuntu-24.04-arm`, benchsane | 1.2% | 82.4% |

*All four runs together, 5,000 trials of each kind per row. The 105% cutoff was picked after seeing this data, so treat its rates as optimistic. The threshold rows in the chart come from a script applying that rule to these measurements, not from running a particular tool.*

What benchsane gives in return is a steadier false-alarm rate. Across the four `ubuntu-latest` runs it stayed between 0.7% and 1.4%, while the 105% rule ranged from 1.4% to 4.9%. The price is missing more real slowdowns. If 10% slowdowns on GitHub's Linux runners are all you need to catch, the simple rule was the better choice here.

I also ran both rules on GitHub's macOS runners, because they are noisier and show what happens to a cutoff picked on Linux. The 105% rule gave 11.0% false alarms there and caught 76.0% of the slowdowns. benchsane gave 1.0% and caught 35.0%.

### The check I committed in advance

The [plan and pass bars](https://github.com/RyanJHamby/benchsane/blob/v0.3.0/journal/decisions.md) for the second run were committed before it started. One bar passed. With 10 runs, benchsane's false-alarm rate was 2.4% on `ubuntu-latest` (95% interval 1.5–3.6) and 1.5% on `ubuntu-24.04-arm` (0.8–2.5), both under 5%. These rates count false alarms in both directions, so they are higher than the ones above.

The other bar failed. Four of the seven numbers I had already published, from the first run, fell outside the new intervals. Three were detection rates I had stated too low, and one was a false-alarm rate I had stated too low (1.5%, then 2.4%). The project now quotes the second run and shows the first beside it. [Full scorecard](https://github.com/RyanJHamby/benchsane/blob/v0.3.0/docs/calibration/holdout-49049675601.md).

## How it works

- **Same machine, taking turns.** Each round runs both versions, in an order that is randomized and then balanced, so a slow or drifting machine affects both.
- **An exact test on the pairs.** A sign test asks how often the new code lost its round. It needs no assumption about how the noise is distributed. A correction for the number of benchmarks keeps large suites from producing extra false alarms.
- **Results you can recheck.** Each run saves every raw timing and the random seed, so the verdict can be recomputed later.

The sign test gives up sensitivity for that. In the second run, four other statistical tests caught 54–63% of 5% slowdowns on `ubuntu-latest` with 10 runs, against 37.8% for the sign test. It stayed the default because it was the only one of the five whose false-alarm interval stayed under 5% there.

Running both versions in one job is not a new idea. [asv](https://github.com/airspeed-velocity/asv), [cbdr](https://github.com/asayers/cbdr) and [tango](https://github.com/bazhenov/tango) all do a form of it. benchsane works across languages, reads the output formats [github-action-benchmark](https://github.com/benchmark-action/github-action-benchmark) reads, needs no server or account, and publishes its error rates with the raw data.

## Limits

- **It costs CI time.** The defaults run your suite 22 to 34 times per job.
- **Ten runs miss small changes.** In the second run they caught 37.8% of 5% slowdowns on `ubuntu-latest`, and 30 runs caught 91.4%.
- **Suites are harder than single benchmarks.** At the defaults, a 10% slowdown in one benchmark of a 10-benchmark suite was caught 67.9% of the time.
- **The evidence is narrow.** The rates come from one small CPU-bound loop on ten jobs per runner type in each run. Memory-heavy, multi-threaded and I/O-heavy code may behave differently.
- **Use it on Linux runners.** GitHub's macOS runners are too noisy to catch small changes.
- **It is early.** The current version is 0.3.0, and the command line can still change.

## Try it

In a repository that already has benchmarks, this prints a GitHub Actions workflow for the harness it finds:

```bash
uvx benchsane@0.3.0 init-ci
```

To regenerate the second run's published numbers from the raw data:

```bash
git clone --branch v0.3.0 https://github.com/RyanJHamby/benchsane && cd benchsane
bash scripts/reproduce.sh 49049675601
```

## How it was built

AI agents (Claude) wrote most of the code, analysis scripts and docs, and drafted this page, under my direction. Their changes went through pull requests that I reviewed and merged. The [engineering journal](https://github.com/RyanJHamby/benchsane/blob/v0.3.0/journal/decisions.md) records the decisions and dead ends.
