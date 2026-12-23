# PM-Twin Model Card

**Model artifact:** `models/model.joblib`\
**Model type:** `sklearn.ensemble.RandomForestClassifier`\
**Project release:** `0.1.0-alpha`\
**Maintainer:** Sina Farhangian\
**Status:** Experimental research and engineering prototype

## 1. Intended purpose

PM-Twin uses a machine-learning classifier to estimate a model-derived
failure-risk score for four simulated CNC machines. The score is used by
the digital-twin simulation and its maintenance policies to demonstrate
predictive-maintenance workflows.

The model is not connected to physical PLCs or live factory sensors. It
has not been validated as a production maintenance or safety system. It
must not be used as the sole basis for real-world maintenance, shutdown,
or safety decisions.

## 2. Data provenance

The model is developed using the AI4I 2020 Predictive Maintenance
Dataset from the UCI Machine Learning Repository.

-   Dataset page:
    https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset
-   DOI: https://doi.org/10.24432/C5HS5C
-   Dataset size: 10,000 observations in the source dataset.
-   Dataset characteristics: synthetic data representing
    predictive-maintenance scenarios.
-   Dataset license: CC BY 4.0, as stated by the UCI dataset record.

The dataset is synthetic and should not be interpreted as a collection
of real operating records from a specific factory or CNC installation.
Dataset attribution and licensing are separate from the Apache-2.0
license applied to the PM-Twin source code.

## 3. Model selection and training procedure

The training workflow in `src/train.py` compares two candidate
estimators:

-   Logistic Regression with `StandardScaler`.
-   Random Forest Classifier.

It compares two feature sets:

-   Base feature set: six input features.
-   Engineered feature set: the six base features plus three engineered
    features.

The workflow generates out-of-fold probabilities using stratified
five-fold cross-validation (`StratifiedKFold`, shuffle enabled, random
state 42). It evaluates candidate combinations using a project-defined
cost function over thresholds from 0.01 to 0.90 in increments of 0.01.
The selected estimator and feature set are then fitted on the full
training input and serialized as a model bundle.

The currently stored artifact was inspected and identified as a
`RandomForestClassifier` using the nine-feature engineered set.

### Stored Random Forest configuration

  Parameter                           Stored value
  --------------------------------- --------------
  `n_estimators`                               200
  `min_samples_leaf`                             3
  `min_samples_split`                            2
  `criterion`                               `gini`
  `max_features`                            `sqrt`
  `bootstrap`                               `True`
  `max_depth`                               `None`
  `class_weight`                            `None`
  `random_state`                                42
  `n_jobs` in serialized artifact                2

The application loader changes the estimator's `n_jobs` setting to 1 at
runtime when that attribute is available. This is a runtime
resource-control setting; it does not retrain the model or alter its
learned tree parameters.

## 4. Input features

The serialized bundle contains the following nine features in this exact
order:

  ---------------------------------------------------------------------------------
                         Order Feature                     Description
  ---------------------------- --------------------------- ------------------------
                             1 `type_code`                 Encoded machine type

                             2 `Air temperature [K]`       Air temperature in
                                                           kelvin

                             3 `Process temperature [K]`   Process temperature in
                                                           kelvin

                             4 `Rotational speed [rpm]`    Rotational speed in
                                                           revolutions per minute

                             5 `Torque [Nm]`               Torque in newton-metres

                             6 `Tool wear [min]`           Tool wear in minutes

                             7 `power_W`                   Engineered power feature

                             8 `temp_diff_K`               Engineered
                                                           temperature-difference
                                                           feature

                             9 `strain`                    Engineered strain
                                                           feature
  ---------------------------------------------------------------------------------

The exact feature order is part of the serialized model contract. The
loader checks that the bundle's feature names and order match the fitted
estimator when fitted feature names are available, and checks the
expected feature count.

## 5. Decision threshold and cost function

The stored decision threshold is **0.31**. In the application, the
model's estimated probability for the positive class is compared with
this threshold to determine whether the simulation should treat the
prediction as an alert.

The training code uses the following project-defined cost:

`Cost = 10 × FN + 1 × Alerts`

where:

-   `FN` is the number of actual positive cases not alerted.
-   `Alerts` is the total number of alerts issued, including alerts on
    both positive and negative cases.
-   The configured missed-failure cost is 10.
-   The configured alert cost is 1.

Because `Alerts` includes all issued alerts, this objective is not
equivalent to `10 × FN + 1 × FP`. The threshold is selected to minimize
this project-specific objective on the out-of-fold predictions generated
from the training input.

The threshold is a project-specific simulation decision. It is not a
universal industrial threshold and should not be transferred to another
machine, dataset, or operating environment without validation.

## 6. Evaluation and interpretation

The training workflow prints cross-validation PR-AUC and the selected
cost for candidate model/feature combinations. The threshold is selected
using the same set of out-of-fold predictions used to compare those
candidates.

Consequently, the selected cross-validation cost is a model-selection
result, not an unbiased final estimate of generalization performance. A
separate, untouched test set should be used for final reporting. Any
reported test metrics should identify the exact dataset split,
positive-class definition, threshold, and metric calculation.

This Model Card does not claim a particular test-set accuracy,
precision, recall, F1-score, PR-AUC, or confusion matrix because those
values have not been established in the inspected model metadata.

## 7. Model bundle and loading safeguards

The artifact `models/model.joblib` is a dictionary containing:

-   `model`: fitted estimator.
-   `features`: ordered feature-name list.
-   `threshold`: decision threshold.

`services/model_loader.py` validates the bundle type, required keys,
presence of `predict_proba`, feature names and uniqueness, threshold
range, positive class, and feature-count/order consistency where
estimator metadata is available.

**Security warning:** Joblib model files use Python pickle-based
serialization. Loading an untrusted or tampered model file can execute
arbitrary code. Load only model artifacts obtained from a trusted
source.

## 8. Software environment recorded for the artifact

The inspected model artifact was read in the following environment:

  Component        Version
  -------------- ---------
  Python            3.13.9
  scikit-learn      1.10.0
  NumPy              2.5.5
  Pandas             3.1.2
  Joblib             1.6.0

The serialized artifact size at inspection time was 3,144,874 bytes.

Serialized scikit-learn models are not guaranteed to be compatible
across arbitrary library versions. Reproducing or loading the artifact
should use the recorded dependency versions unless compatibility has
been tested.

## 9. Limitations and responsible use

-   The classifier scores the current reading; it does not forecast a future
    failure. Most alerts coincide with a failure condition that is already true,
    so in the simulated policy experiment (20 seeds, 500 steps) the model-based
    policy costs about the same as purely corrective maintenance.
-   The source dataset is synthetic and may not represent the
    distributions, failure mechanisms, sensor quality, or operating
    conditions of real industrial equipment.
-   The model is demonstrated within a controlled simulation of virtual
    CNC machines.
-   No claim is made that the model has been validated on live
    industrial sensor streams.
-   The model-derived score is not a calibrated probability for every
    real-world machine or environment unless calibration has been
    separately established.
-   The threshold and cost function encode project-specific assumptions
    about missed failures and issued alerts.
-   Distribution shift, machine-specific behaviour, sensor faults,
    maintenance history, and changes in operating conditions may reduce
    performance.
-   Human review and independent engineering validation are required
    before any real-world operational use.

## 10. Reproducibility

The model-training workflow is implemented in `src/train.py`. The
preparation workflow is implemented in `src/prepare.py`. The model
bundle is loaded and validated by `services/model_loader.py`.

For reproducibility, retain the source dataset attribution, dependency
versions, training configuration, feature order, threshold-selection
procedure, and evaluation split alongside each future model release. A
future release should also record a cryptographic checksum for the exact
model artifact.

------------------------------------------------------------------------

**Maintainer:** Sina Farhangian\
**Project:** PM-Twin --- An AI-Driven Digital-Twin Prototype for
Predictive Maintenance\
**Repository:** https://github.com/sinafarhangain
