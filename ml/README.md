# ml/

- `data/sample_listings.json`: 34 invented listings (Kandy area plus two in Colombo for distance tests)
- `data/labelled_queries.json`: 42 starter queries, each with the listing ids that satisfy it
- `evaluate.py`: precision and hit-rate for keyword-only vs semantic-only vs hybrid (see the docstring)
- `simulate.py`: static vs adaptive ranking in a labelled SYNTHETIC simulator; writes `results/` (see `docs/LEARNING.md`)

**The labels are a first draft.** The team must review them and add their own, including tricky or misspelled queries and Sinhala/Tamil ones, before quoting any number in the Devpost write-up. Never report numbers from a set you tuned the weights on without saying so: keep roughly a third of the queries aside as a test set.

**On the 80% target:** most queries here have only 1 to 3 correct listings, so raw P@5 cannot exceed about 0.3 however good the search is. `evaluate.py` therefore also reports P@k with k = min(5, number of relevant) as well as Hit@5 and MRR. Decide which one you call "Precision@5" and state its definition when you report it.
