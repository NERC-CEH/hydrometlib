import math
from datetime import datetime

import polars as pl

from hydrometlib._dispatch import Attribute, flexible


@flexible
def net_radiation(swin: pl.Expr, swout: pl.Expr, lwin: pl.Expr, lwout: pl.Expr) -> pl.Expr:
    r"""Calculate net radiation (rn) [W m-2]

    The difference between the downward and upward total radiation.

    .. math::

        R_n = (SW_{in} - SW_{out}) + (LW_{in} - LW_{out})

    Reference:
        FAO-56 Chapter 3 (eq. 40) https://www.fao.org/4/x0490e/x0490e07.htm#net%20radiation%20(rn)

    Args:
        swin: Incoming shortwave radiation [W m-2]
        swout: Outgoing shortwave radiation [W m-2]
        lwin: Incoming longwave radiation [W m-2]
        lwout: Outgoing longwave radiation [W m-2]

    Returns:
        Expression or Series computing rn [W m-2]
    """
    return swin - swout + lwin - lwout


@flexible
def mean_soil_heat_flux(g1: pl.Expr, g2: pl.Expr) -> pl.Expr:
    r"""Calculate the mean soil heat flux (g) from two soil heat flux measurements [W m-2]

    Soil heat flux defines the amount of thermal energy transferred through the soil, in a vertical
    direction, per unit of time.

    .. math::

        G = \frac{G_1 + G_2}{2}

    Args:
        g1: Soil heat flux measurement 1 [W m-2]
        g2: Soil heat flux measurement 2 [W m-2]

    Returns:
        Expression or Series computing g [W m-2]
    """
    return pl.mean_horizontal(g1, g2)


@flexible
def mean_sea_level_pressure(pa: pl.Expr, ta: pl.Expr, altitude: Attribute) -> pl.Expr:
    r"""Calculate mean sea level pressure (mslp) [hPa]

    Adjusts measured atmospheric pressure to its sea-level equivalent. Measured pressure depends on the
    altitude of the sensor. This converts it to the pressure that would be observed at sea level, using
    the site altitude and air temperature to account for the decrease in pressure with height according
    to the standard atmosphere model.

    .. math::

        p_{msl} = p_a \left( 1 - \frac{0.0065 \, z}{T_a + 0.0065 \, z + 273.15} \right)^{-5.257}

    where :math:`z` is the site altitude [m] and :math:`T_a` the air temperature [Celsius].

    References:
        - US Standard Atmosphere, (eq. 33a): https://ntrs.nasa.gov/api/citations/19770009539/downloads/19770009539.pdf
        - FAO-56 Chapter 3 (eq. 7) https://www.fao.org/4/x0490e/x0490e07.htm

    Args:
        pa: Atmospheric pressure [hPa]
        ta: Air temperature [Celsius]
        altitude: Site attribute - site altitude [m]

    Returns:
        Expression or Series computing mslp [hPa]
    """
    return pa * (1 - ((0.0065 * altitude) / (ta + (0.0065 * altitude) + 273.15))).pow(-5.257)


@flexible
def absolute_humidity(ta: pl.Expr, rh: pl.Expr) -> pl.Expr:
    r"""Calculate absolute humidity Q [g m-3]

    A measure of the actual amount of water vapor in the air.

    .. math::

        Q = \frac{6.112 \, \exp\!\left( \dfrac{17.67 \, T_a}{T_a + 243.5} \right) \times 2.1674 \times RH}
                 {T_a + 273.15}

    with :math:`T_a` in Celsius and :math:`RH` as a percentage. The derivation of the constants is
    set out step by step below.

    References:
        - Saturation vapour pressure (step 1): Bolton, D. (1980). The computation of equivalent potential
            temperature. Monthly Weather Review, 108(7), 1046-1053, eq. 10
            https://doi.org/10.1175/1520-0493(1980)108%3C1046:TCOEPT%3E2.0.CO;2
        - Absolute humidity from vapour pressure (steps 3-4): WMO Guide to Instruments and Methods of
            Observation (WMO-No. 8), Volume I, Chapter 4 "Measurement of humidity" - Annex 4.A

    Steps to derive Q:

    (1) Saturation vapour pressure [Bolton 1980, eq. 10], in hPa
        (The vapour pressure when air is fully saturated (RH = 100%))
        Psat = 6.112 exp((17.67 Tc) / (Tc + 243.5))

    (2) Actual vapour pressure at any relative humidity (RH):
        P = 6.112 exp((17.67 Tc) / (Tc + 243.5)) * RH/100

    (3) Apply the ideal gas law:
        PV = nRT, => n = PV/RT
        [where P = Pressure of the gas, V = Volume occupied by the gas, R = universal gas constant, T = Temperature]

        Set V=1 to get density per cubic metre
        n = P / RT

        Multiply by molecular weight of water = 18.02 grams/mol
        Q = 18.02 * P / RT

        Substitute P from step 2, scaling it from hPa to Pa (x100) so it matches the units of R:

        Q = (18.02 * 100 * 6.112 * exp((17.67 Tc) / (Tc + 243.5)) * RH/100) / (R Tk)

    (4) Plug in the constants
        R = 8.314 J mol-1 K-1
        18.02 / 8.314 = 2.1674

        The hPa -> Pa scaling (x100) cancels the RH percentage (/100), so RH enters as a percentage
        and no factor of 100 survives:

        Q = 6.112 * exp((17.67 Tc) / (Tc + 243.5)) * RH * 2.1674 / Tk

        where Tc is air temperature in Celsius and Tk = Tc + 273.15 is the same temperature in Kelvin.

    Args:
        ta: Air temperature [Celsius]
        rh: Relative humidity [%]

    Returns:
        Expression or Series computing absolute humidity, Q [g m-3]
    """
    q1 = ((17.67 * ta) / (ta + 243.5)).exp()
    q2 = 273.15 + ta

    return (6.112 * q1 * rh * 2.1674) / q2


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


@flexible
def albedo(swin: pl.Expr, swout: pl.Expr, solar_zenith_angle: pl.Expr) -> pl.Expr:
    r"""Calculate albedo [unitless fraction]

    The ratio of reflected solar radiation to the total incoming solar radiation.

    .. math::

        \alpha = \operatorname{clip}\!\left( \frac{SW_{out}}{SW_{in}},\; 0,\; 1 \right)
        \qquad \text{for } SW_{in} > 0 \text{ and } \cos\theta_s > 0

    where :math:`\theta_s` is the solar zenith angle; :math:`\alpha` is null outside these conditions
    (for example at night).

    References:
        - FAO-56 Chapter 3 https://www.fao.org/4/x0490e/x0490e07.htm
        - https://onlinelibrary.wiley.com/doi/epdf/10.1002/hyp.14048

    This calculation does not account for correction due to site being on a slope.

    Args:
        swin: Shortwave incoming radiation [W m-2]
        swout: Shortwave outgoing radiation [W m-2]
        solar_zenith_angle: Solar zenith angle [radians]

    Returns:
        Expression or Series for albedo. Value is null at night or where invalid, otherwise between 0 and 1.
    """
    albedo_expr = pl.when((swin.is_not_null()) & (swin > 0)).then(swout / swin).otherwise(None)

    # Remove nighttime values
    swin_clear = solar_zenith_angle.cos()
    albedo_day = pl.when(swin_clear > 0).then(albedo_expr).otherwise(None)

    return albedo_day.clip(0.0, 1.0)


@flexible
def is_snow_day(albedo_expr: pl.Expr, albedo_min_threshold: Attribute, albedo_max_threshold: Attribute) -> pl.Expr:
    r"""Calculate if a given day is a snow day. True is snow, False if not.

    .. math::

        \text{snow}_t =
        \begin{cases}
        \alpha_t \ge \tau_{max} & \text{if } \alpha_{t-1} \text{ is null} \\
        \alpha_t \ge \tau_{min} & \text{if } \alpha_{t-1} \ge \tau_{max} \\
        \alpha_t \ge \tau_{max} & \text{otherwise}
        \end{cases}

    where :math:`\alpha_t` is today's albedo, :math:`\alpha_{t-1}` yesterday's, :math:`\tau_{min}` the
    lower threshold and :math:`\tau_{max}` the upper. Below the corresponding threshold the result is
    ``False``; if it falls between the two it is null.

    Simple rules:
        - If today's albedo is None, then is_snow_day is None
        - albedo >= albedo_max_threshold is a proxy for is_snow_day = True
        - albedo < albedo_min_threshold is a proxy for is_snow_day = False

    Normally: albedo_min_threshold = 0.5, albedo_max_threshold = 0.35, see: https://doi.org/10.1002/hyp.14048

    Complex rules:
        - It is more likely that today is (not) a snow day if yesterday was (not).
        - If there was snow the previous day, i.e. the previous day's albedo >= 0.5, then
            the current day is a snow day if the albedo > 0.35.
        - If there was no snow the previous day, i.e. the previous day's albedo < 0.5, then
            the current day is a snow day if the albedo >= 0.5.

    Args:
        albedo_expr: Albedo - measure of reflection with values between 0 and 1 [unitless fraction]
        albedo_min_threshold: Site attribute - albedo threshold below which there is no snow
            [unitless fraction, 0-1]
        albedo_max_threshold: Site attribute - albedo threshold above which there is snow
            [unitless fraction, 0-1]

    Returns:
        Expression or Series with boolean values.

    Note:
        Order-dependent: rows must be sorted by time (one row per day), as the calculation
        compares each day with the previous one.
    """
    albedo_prev = albedo_expr.shift()
    return (
        pl.when(albedo_prev.is_null())
        .then(
            pl.when(albedo_expr >= albedo_max_threshold)
            .then(True)
            .when(albedo_expr < albedo_min_threshold)
            .then(False)
            .otherwise(None)
        )
        .when(albedo_prev >= albedo_max_threshold)
        .then(
            pl.when(albedo_expr >= albedo_min_threshold)
            .then(True)
            .when(albedo_expr < albedo_min_threshold)
            .then(False)
            .otherwise(None)
        )
        .otherwise(
            pl.when(albedo_expr >= albedo_max_threshold)
            .then(True)
            .when(albedo_expr < albedo_max_threshold)
            .then(False)
            .otherwise(None)
        )
    )
