# Zippto Night Owl

Should Zippto keep midnight to 4 AM delivery? An analysis of about 340,000 raw orders over 16 weeks.

**Answer:** end free night delivery, keep nights in Bengaluru and Mumbai at the Rs 25 fee, and stop them in Gurugram and Hyderabad.
The full case is in [the report](report/Zippto_Night_Owl_Report.pdf); page 1 is the CFO memo.

| What | Where |
|---|---|
| Cleaning | `sql/01_clean.sql` |
| Margin per order | `sql/02_margin.sql` |
| The 12 questions | `sql/03_questions.sql` |
| Experiment, spillover, forecast | `src/experiment.py` |
| Dashboard | `app.py` (chat rules in `src/ask.py`) |
| Report | `src/report.py` writes `report/Zippto_Night_Owl_Report.pdf` |
| Checks | `tests/` |

## Run it

```
pip install -r requirements-dev.txt
python src/build.py        # downloads the dataset if missing, cleans it, answers the 12 questions
python src/experiment.py
python src/report.py
python -m pytest tests
streamlit run app.py
```

The dashboard reads `data/processed/`, which is committed, so it runs without the raw data.
