# Dataset Source and Attribution

## Dataset

Amazon Last Mile Routing Research Challenge (2021)

Copyright Amazon.com, Inc. or its affiliates. All rights reserved.

Source:
https://registry.opendata.aws/amazon-last-mile-challenges/

## Dataset License

Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0).

https://creativecommons.org/licenses/by-nc/4.0/

The original dataset remains subject to its respective license.

## Project Purpose

RoutePulse is an independent educational analytics portfolio project demonstrating data engineering, SQL analytics, operational reporting, and business intelligence.

This project is not affiliated with, sponsored by, or endorsed by Amazon.

## Dataset Scope

The project uses historical last-mile delivery training data.

- Routes: 6,112
- Stops: 904,527
- Packages: 1,457,175
- Delivery stations: 17

The dataset does not represent current Amazon operations or line-haul transportation performance.

## Data Transformations

- Normalization of non-standard JSON constants into missing values.
- Transformation of nested JSON into relational tables.
- Calculation of package volumes from recorded dimensions.
- Preservation and identification of missing values.
- SQL-based data quality validation.

## Data Distribution

Raw datasets and generated databases are excluded from this repository.

Users must obtain the original dataset directly from its official source and comply with the applicable licensing terms.