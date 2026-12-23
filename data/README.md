# Data provenance

The project uses the **AI4I 2020 Predictive Maintenance Dataset** from the UCI Machine Learning Repository.

- Dataset page: https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset
- Dataset DOI: https://doi.org/10.24432/C5HS5C
- The dataset is synthetic, as described by its UCI record.
- The dataset record lists a CC BY 4.0 license. Preserve attribution and comply with the dataset's license when redistributing it.

Generated `train.csv` and `test.csv` files are derived artifacts and should normally be recreated using the project's preparation workflow rather than committed alongside the original dataset.

Do not place operational factory data or private SQLite databases in this directory in a public repository.
