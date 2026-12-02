import math
from datetime import datetime

import polars as pl

from hydrometlib._dispatch import Attribute, flexible


@flexible
def solar_zenith(time: pl.Expr, latitude: Attribute) -> pl.Expr:
    r"""Calculate the solar zenith angle (theta_s) [radians]

    The angle of the sun from the vertical: 0 when the sun is directly overhead, ``pi / 2`` at the
    horizon and ``pi`` at the nadir. ``cos(theta_s) > 0`` means the sun is above the horizon, which
    is used as a proxy for daylight hours.

    This is an approximate calculation: the hour angle is taken straight from the clock time and the
    declination from a simple day-of-year formula, so longitude and the equation of time are not
    accounted for.

    .. math::

        \begin{aligned}
        H &= \left( t_\mathrm{hour} + \frac{t_\mathrm{min}}{60} - 12 \right) \cdot \frac{15\pi}{180} \\[4pt]
        \delta &= -\,\frac{23.44\pi}{180} \, \cos\!\left( \frac{360}{365}\,(n + 10) \cdot \frac{\pi}{180} \right)
            \\[4pt]
        \theta_s &= \arccos\!\left( \sin\phi \, \sin\delta + \cos\phi \, \cos\delta \, \cos H \right)
        \end{aligned}

    where :math:`H` is the hour angle, :math:`\delta` the solar declination, :math:`n` the ordinal
    day of the year and :math:`\phi` the latitude in radians.

    References:
        - Taken from https://en.wikipedia.org/wiki/Solar_zenith_angle, with some approximations.

    Args:
        time: Datetime column of the observations [local clock time]. The hour angle is taken
            straight from the clock time, so this must be a local time in which solar noon is
            approximately 12:00 - longitude and the equation of time are not accounted for.
            For UK sites, UTC is close enough; do not pass a summer-time (BST) clock.
        latitude: Site attribute - site latitude [degrees, positive north]

    Returns:
        Expression or Series for solar zenith angle, theta_s [radians]
    """
    # hour angle [radians]: used solar noon ~ 12:00
    h = (time.dt.hour() + time.dt.minute() / 60.0 - 12.0) * (pl.lit(15).radians())

    # number of days after beginning of year
    ordinal_days = time.dt.ordinal_day()

    # Declination delta (radians)
    axis_tilt = 23.44  # tilt of the Earth, degrees
    delta = -pl.lit(axis_tilt).radians() * (((360 / 365) * (ordinal_days + 10.0)).radians()).cos()

    # Convert latitude to radians
    phi = latitude.radians()

    # cos(theta_s)
    cos_theta_s = phi.sin() * delta.sin() + phi.cos() * delta.cos() * h.cos()

    # Return solar zenith angle in radians
    return cos_theta_s.arccos()


@flexible
def is_daylight(time: pl.Expr, latitude: Attribute, longitude: Attribute) -> pl.Expr:
    r"""Calculate which time steps are during daylight hours. True in daylight and False at night.

    Daylight is the time from sunrise to sunset, with the sun's centre 0.833 degrees below the horizon at both, which
    allows for the sun's size and the bending of its light by the atmosphere. Sunrise and sunset calculations
    come from the NOAA solar calculator https://gml.noaa.gov/grad/solcalc/calcdetails.html

    The calculation has these steps:

    1. The Julian century :math:`T` of each timestamp.
    2. The sun's declination :math:`\delta` (its tilt towards the equator) and the equation of time (how far the sun
       runs ahead of or behind the clock, in minutes), both from :math:`T`.
    3. The hour angle of sunrise :math:`H`, where :math:`\phi` is the latitude:

    .. math::

        \cos H = \frac{\cos 90.833^\circ}{\cos\phi \cos\delta} - \tan\phi \tan\delta

    4. Solar noon, sunrise and sunset, as a fraction of the (UTC) day:

    .. math::

        \text{noon} = \frac{1}{2} - \frac{\lambda}{360} - \frac{E}{1440}, \qquad
        \text{sunrise, sunset} = \text{noon} \mp \frac{H}{360}

    where :math:`\lambda` is the longitude in degrees, positive east, and :math:`E` is the equation of time.
    It is daylight when the time of day is within :math:`H / 360` of solar noon, counted round midnight where that is
    shorter. In polar day the result is always True, and in polar night always False.

    Assumed accurate for years 1800 to 2100.

    References:
        - NOAA Global Monitoring Laboratory, solar calculator https://gml.noaa.gov/grad/solcalc/calcdetails.html
        - Meeus, J. (1998) Astronomical Algorithms, 2nd edition, chapters 22, 23, 25 and 28.
        - Carslaw, D. C. and Ropkins, K. (2012) openair, ``cutData`` type "daylight".

    Args:
        time: Datetime column of the observations [UTC if it has no time zone]
        latitude: Site attribute - site latitude [degrees, positive north]
        longitude: Site attribute - site longitude [degrees, positive east]

    Returns:
        Expression or Series for whether it is daylight (True) or night (False), null where an input is missing
    """
    minutes_per_day = 24 * 60
    seconds_per_day = minutes_per_day * 60
    days_per_century = 365.25 * 100
    minutes_per_degree = minutes_per_day / 360
    arcsecond = math.radians(1 / 3600)
    j2000 = pl.lit(datetime(2000, 1, 1, 12))  # zero point of t; earlier times give negative t

    time = time.dt.convert_time_zone("UTC").dt.replace_time_zone(None)  # a time with no time zone is taken as UTC

    # time of day as a fraction of the day, and the Julian century (the time scale of the formulas)
    day_fraction = (
        time.dt.hour().cast(pl.Int64) * 3600 + time.dt.minute().cast(pl.Int64) * 60 + time.dt.second().cast(pl.Int64)
    ) / seconds_per_day
    t = (time - j2000).dt.total_seconds() / (seconds_per_day * days_per_century)

    # mean longitude and mean anomaly [radians], and eccentricity: fits to the Earth's orbit,
    mean_long = ((280.46646 + t * (36000.76983 + t * 0.0003032)) % 360).radians()  # Meeus eq. 25.2
    mean_anom = (357.52911 + t * (35999.05029 - 0.0001537 * t)).radians()  # Meeus eq. 25.3
    eccentricity = 0.016708634 - t * (4.2037e-05 + 1.267e-07 * t)  # Meeus eq. 25.4

    # true minus mean longitude [radians]: Kepler's equation as a series in the eccentricity
    equation_of_centre = (
        (2 * eccentricity - eccentricity**3 / 4) * mean_anom.sin()
        + (5 / 4 * eccentricity**2 - 11 / 24 * eccentricity**4) * (2 * mean_anom).sin()
        + 13 / 12 * eccentricity**3 * (3 * mean_anom).sin()
    )

    # the Moon's ascending node, aberration and nutation [radians]: Meeus chapters 22, 23 and 25
    node = (125.04 - 1934.136 * t).radians()
    aberration = 20.4955 * arcsecond
    nutation_long = -17.20 * arcsecond * node.sin()
    nutation_obliquity = 9.20 * arcsecond * node.cos()
    apparent_long = mean_long + equation_of_centre - aberration + nutation_long

    # the Earth's tilt [radians]: 23 degrees 26' 21.448" at J2000, IAU 1980 polynomial, Meeus eq. 22.2 and 25.8
    tilt_j2000 = 23 * 3600 + 26 * 60 + 21.448
    obliquity = (tilt_j2000 - t * (46.815 + t * (0.00059 - t * 0.001813))) * arcsecond + nutation_obliquity
    declination = (obliquity.sin() * apparent_long.sin()).arcsin()

    # equation of time [minutes]: Smart's series, Meeus eq. 28.3
    var_y = (obliquity / 2).tan() ** 2
    equation_of_time = (
        minutes_per_degree
        * (
            var_y * (2 * mean_long).sin()
            - 2 * eccentricity * mean_anom.sin()
            + 4 * eccentricity * var_y * mean_anom.sin() * (2 * mean_long).cos()
            - 1 / 2 * var_y**2 * (4 * mean_long).sin()
            - 5 / 4 * eccentricity**2 * (2 * mean_anom).sin()
        ).degrees()
    )

    # hour angle of sunrise [degrees]; the cosine is held to -1..1 for polar day and night
    phi = latitude.radians()
    # about 34' of refraction and 16' for the sun's radius below the horizon, rounded as in NOAA and openair
    cos_zenith_at_horizon = math.cos(math.radians(90.833))
    cos_h = (cos_zenith_at_horizon / (phi.cos() * declination.cos()) - phi.tan() * declination.tan()).clip(-1, 1)
    hour_angle = cos_h.arccos().degrees()

    # solar noon, and the time from it to sunrise or sunset, as fractions of the UTC day
    noon = 1 / 2 - longitude / 360 - equation_of_time / minutes_per_day
    half_day = hour_angle / 360

    # time to the nearest solar noon, so that days that cross midnight UTC (far from Greenwich) work
    from_noon = ((day_fraction - noon + 0.5) % 1 - 0.5).abs()
    margin = half_day - from_noon
    return pl.when(margin.is_not_nan()).then((margin > 0) | (hour_angle == 180))
