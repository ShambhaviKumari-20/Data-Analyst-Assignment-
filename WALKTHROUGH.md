# Walkthrough notes (private prep, not in the repo)

The brief says the walkthrough asks about a cleaning decision, the margin calculation, and whether the experiment could be wrong.

## A cleaning decision: time zones
- `legacy_pos` rows end in `Z` (UTC); `app` rows are IST. We add 330 minutes to the UTC ones.
- Proof: some orders were logged by both systems. After the shift, the two copies match to the second.
- Why it matters: without it, night orders since launch would be 23,837 instead of 29,343.

## Second cleaning decision: refunds
- Refund rows have ids like `O0306630-R`. Strip `-R` to find the original order.
- Refunds count in the original order's period, because the refund timestamp is when the refund was issued.

## Margin for one night order
22% x (GMV - discount) + fee - 58 rider - 7 packaging - store cost.
- Average: 102.13 + 11.58 - 58 - 7 - 70.23 = -21.52.
- Store cost: 2,300 divided by that store's orders that night. 16 stores x 56 nights x 2,300 = 20,60,800 in total.
- Nights with no orders would be spread over that city-week's orders (`idle_share`). In this data there were none.
- Break-even at the Rs 25 fee: 2,300 / about 62 = about 37 orders per store-night.

## Could the experiment be wrong?
- Randomisation: group sizes, city mix and pre-launch orders all match.
- Q12 says +14.9%, but by week it goes 37%, 27%, 12%, 14%, 10%, 13%, 7%, 0%. That is a novelty effect.
- Week 8 alone has a range of about -7% to +7%, so "zero" is an estimate.
- The groups share riders and stores, so one could affect the other.
- Only the fee was randomised. The experiment does not prove what launching nights did.

## Terms to be able to explain
- **Welch t-test:** compares two averages without assuming equal spread.
- **Intention to treat:** everyone assigned counts, even users who never ordered.
- **Delta method:** gives a confidence interval for a ratio, such as % lift.
- **p-value:** how often a gap this big would appear if there were no real effect.
