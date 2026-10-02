# Lead categories: draft for the founder to edit

Draft of 2026-10-02. Customers filter their leads by these categories, so the list should be
categories a customer would choose between. Edit anything below: names, definitions, which
categories exist. Until the dashboard's Settings page exists (Stage B), send your edits and
they'll be put in place, along with the keyword rules and test data that use these names.

## The draft list

Shares come from 198 lead-like permits (worth $25,000 or more, with a licensed contractor) issued
from September 2025 to September 2026, each labelled by hand.

| Category | Share | What it covers | What it doesn't | Typical description |
| --- | --- | --- | --- | --- |
| Kitchen or bath remodel | 27% | Work limited to kitchens and bathrooms, including fixtures, cabinets and the wiring and plumbing that goes with them | Jobs that also change other rooms or the layout (Interior remodel) | "unit 1211: one kitchen one bathroom remodel in kind" |
| Interior remodel | 17% | Residential interior renovation beyond kitchens and bathrooms: added bedrooms, changed layouts, whole-unit refurbishments, ground-floor build-outs | Commercial interiors (Tenant improvement) | "1/f: new bedroom, new bathroom, media room, wetbar and laundry" |
| Tenant improvement | 14% | Interior work in offices, shops, restaurants, labs and other commercial space | Building systems work on its own (Mechanical, electrical or plumbing) | "3rd fl - tenant improvement: new offices, conference rooms, restrooms" |
| Roofing | 7% | Reroofing and roof replacement | Roof framing as part of a bigger job | "re-roofing: remove and replace roofing material" |
| Facade, decks and repairs | 7% | Exterior repairs, stucco, dry rot, waterproofing, decks, stairs, balconies, fire-damage repair | New siding or windows (Windows, doors or siding) | "replace failing stucco, install waterproofing membrane" |
| Fire protection | 6% | Fire alarm and sprinkler systems | Sprinklers mentioned as part of a build-out | "upgrade existing fire alarm system to comply with sffc 1103.7.6.1" |
| Seismic or foundation | 4% | Seismic strengthening, foundations, underpinning, shoring | Footings for a new deck (Facade, decks and repairs) | "replace existing brick foundation with new concrete foundation" |
| Mechanical, electrical or plumbing | 4% | HVAC, electrical and plumbing work on its own, including deferred building-systems permits | The same work inside a kitchen or bathroom remodel | "suite 100 and 210: deferred electrical" |
| Addition | 3% | New floor area added to an existing building: horizontal, vertical, rear | Rooms built inside the existing envelope (Interior remodel) | "rear horizontal addition and interior remodel" |
| ADU or unit legalization | 3% | Accessory dwelling units and legalized units, even when built new | | "convert 848 sf to adu: 1bed/1bth" |
| Solar or EV charging | 2% | Solar panels, batteries, EV chargers | An EV charger added within a bigger remodel | "solar permit: installing 12 solar pv modules" |
| Windows, doors or siding | 2% | Replacing windows, doors or siding on their own | Windows replaced as part of a remodel | "facade siding replacement" |
| New construction | 1% | New buildings | New ADUs (ADU or unit legalization) | "erect 4 stories type va over 1a basement, 4 unit residential building" |
| Other | 6% | Wireless antennas, demolition, permit renewals, pools, site work, anything else | | "recommencement and completion of work approved under pa#…" |

## Questions for you

1. **Is the list the right size?** 13 categories plus Other. The four smallest (Solar or EV
   charging, Windows, doors or siding, New construction, ADU or unit legalization) are each 3% or
   less. Do customers care about them separately, or should some fold into others?
2. **Kitchen and bath together or apart?** They're together because many permits do both. A
   kitchen supplier might want kitchens only.
3. **Roofing, windows and siding are moving to PermitSF** (see data-sources.md), so these
   categories will mostly empty out of our source. Keep them for now, or drop them?
4. **Who are the customers?** If they are mostly subcontractors looking for general contractors,
   categories that describe the job size or type may matter more than the trade.

## How labelling uses this list

- **Keyword rules** in `src/sitestart/leads/label_rules.py` label the clear-cut permits, about
  two thirds. Measured against the 198 hand-labelled permits in
  `tests/fixtures/labels/reference_set.csv`, they agree with every hand label. On 50 permits
  they hadn't seen, they were 89% right before three fixes, so expect a little lower in practice.
- **Claude** labels the rest and writes every summary, guided by the instruction in Settings,
  which repeats the trickiest boundaries above (ADR-028).
- **Your corrections**, made on the dashboard in Stage C, are shown to Claude as examples.

Changing a category name means changing it in four places: Settings, the keyword rules, the
instruction and the hand-labelled reference set. A test fails if the rules or the reference set
use a name that isn't in the draft list. A rule naming a category missing from Settings is
simply skipped, and Claude decides those permits instead.
