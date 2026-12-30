# Data sources

## RTPTorrent 1.1

- Source: https://zenodo.org/records/4046180, file `rtp-torrent-v11.zip`
- Authors: Toni Mattis, Patrick Rein, Falco Dürsch, Robert Hirschfeld. "RTPTorrent: An Open-source Dataset for Evaluating Regression Test Prioritization", MSR 2020, https://doi.org/10.1145/3379597.3387458
- Built by its authors from TravisTorrent and GHTorrent.
- Licence: Creative Commons Attribution 4.0 International, as named on the Zenodo record, https://creativecommons.org/licenses/by/4.0/
- Fetched: 2026-12-31, once, from the official download link. Only the CSV tables were read out of the 5 GB zip, by HTTP range requests. The git repositories in it were not fetched.
- In this repo: no raw data. `src/skipproof/data/model.json` holds nine fitted numbers, and `results.json` holds scores for each project.
- Changes made: jobs with the same commits and close job numbers were joined into builds, and test results were summed up into the scores shown.

## Made-up data

The shop project in the demo and the small tables in the tests are invented.
