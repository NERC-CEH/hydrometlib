# NOAA solar calculations

Test data for `hydrometlib.meteorology.is_daylight`, from NOAA's solar calculator spreadsheet:

- File: https://gml.noaa.gov/grad/solcalc/NOAA_Solar_Calculations_day.xls
- Method: https://gml.noaa.gov/grad/solcalc/calcdetails.html

Each CSV is the spreadsheet's result for one place and one day, every 6 minutes from 00:00 to 23:54. The spreadsheet's
time zone is set to 0, so times are UTC.

| Column | Meaning |
|---|---|
| `time` | Time [UTC] |
| `latitude` | Latitude [degrees, positive north] |
| `longitude` | Longitude [degrees, positive east] |
| `daylight` | TRUE where the spreadsheet's "Solar Elevation Angle (deg)" is above -0.833, its sunrise and sunset threshold |

## Test cases

| File | Latitude, longitude | Date | Tests |
|---|---|---|---|
| `london_longest-uk-day.csv` | 51.5, -0.13 | 2025-06-21 | Longest day, close to Greenwich |
| `london_shortest-uk-day.csv` | 51.5, -0.13 | 2025-12-21 | Shortest day, close to Greenwich |
| `london_leap-day.csv` | 51.5, -0.13 | 2024-02-29 | Leap day |
| `london_prior-to-2000.csv` | 51.5, -0.13 | 1950-06-21 | Date before J2000, where the formulas' time is negative |
| `tromso_polar-day.csv` | 69.65, 18.96 | 2025-06-21 | Polar day: the sun never sets |
| `tromso_polar-night.csv` | 69.65, 18.96 | 2025-12-21 | Polar night: the sun never rises |
| `tromso_evening-set-and-rise.csv` | 69.65, 18.96 | 2025-05-15 | Sunset and the next sunrise both before midnight UTC |
| `quito_equator-equinox.csv` | -0.18, -78.47 | 2025-09-22 | Equator, at the equinox |
| `sydney_south-hemisphere-summer.csv` | -33.87, 151.21 | 2025-12-21 | Southern hemisphere, daylight crosses midnight UTC |
| `anchorage_far-north-west.csv` | 61.22, -149.9 | 2025-06-21 | Far north and west, daylight crosses midnight UTC |
| `apia_east-of-date-line.csv` | -13.83, -171.76 | 2025-12-21 | Just east of the date line |
| `suva_west-of-date-line.csv` | -18.14, 178.44 | 2025-06-21 | Just west of the date line |
