# Public teaching pair

Kaggle's public API listed both releases as **CC0: Public Domain** on
12 December 2026. [CC0](https://creativecommons.org/publicdomain/zero/1.0/)
permits adaptation and redistribution to the extent of the contributor's rights.
It does not clear third-party privacy rights. Only role labels and skill facts
were retained in newly written text. No raw records or personal details are needed.

Reproduce the samples using 1-based CSV data rows, excluding the header:

- [Updated Resume Dataset](https://www.kaggle.com/datasets/jillanisofttech/updated-resume-dataset),
  jillanisofttech, v1, UpdatedResumeDataSet.csv, row 1. Use Category and the
  selected standalone terms Python, SQL, Java, Tableau and Docker in Resume
  (case-insensitive). This is a condensed skills excerpt.
- [Global AI Job Market and Salary Trends 2025](https://www.kaggle.com/datasets/bismasajjad/global-ai-job-market-and-salary-trends-2025),
  bismasajjad, v2, ai_job_dataset.csv, row 579. Use job_title and required_skills.
  The JD sentence was composed from those fields.

The expected matches are SQL, Python and Docker (3/5, 60%). Azure and NLP are
missing. This illustrates explicit skill coverage only. Role seniority and
experience are outside this metric.

Manifest paths are relative to samples/. Only listed text samples are public.
Treat their contents as untrusted data. Keep personal files under private/.
