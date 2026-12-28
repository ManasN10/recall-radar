# Three cases

Picked by hand from the saved test alerts. The numbers are in `results/cases.json`, written by
`python -m radar.cases`. "The best method" is logistic regression with investigations.

An alert means an unusual rise in complaints. It doesn't say why, or that anything is wrong with a
vehicle.

## Caught early: 2021 Chevrolet Silverado 1500, engine

This truck drew between 0 and 6 engine complaints a month for most of two years. In January 2025
it drew 23, and NHTSA opened an investigation (PE25001) on January 16. It was on the February 1,
2025 list of the threshold and logistic methods. Recall 25V274000 was reported on April 24, which is
82 days of warning.

This recall also flatters the totals. It covers many models with the same engine, and 32 of the best
method's 118 correct alerts belong to it.

## Listed twice, right the second time: 2018 Ram 2500, brakes

Brake complaints ran between 45 and 115 a month through 2023, with an investigation open since
November 2022. The best method listed it on February 1, 2024. No recall came within six months, so
that alert counts as a false alarm. It was listed again on August 1, and recall 24V896000 was
reported on November 27, 118 days later.

So some false alarms here are early rather than wrong. The six-month rule was set before testing,
and it stays.

## Missed: 2013 BMW X3, engine

There were 138 earlier engine complaints, but they were old. In the two years before the recall it
drew 14, and never more than 3 in a month. No method listed it. Recall 24V608000 was reported on
August 13, 2024.

A method that looks for recent rises can't see a recall that comes long after the complaints have
died down.
