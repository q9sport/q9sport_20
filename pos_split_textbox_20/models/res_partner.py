    # -*- coding: utf-8 -*-
    import json
    import logging
    import re
    import socket
    from urllib.parse import quote, urlencode
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError
    
    from odoo import api, fields, models, _
    from odoo.exceptions import AccessError, UserError, ValidationError
    
    
    _logger = logging.getLogger(__name__)
    
    QNAS_API_URL = "https://qnas.qa/get_buildings"
    QNAS_CONNECT_TIMEOUT = 10
    
    
    class ResConfigSettings(models.TransientModel):
        _inherit = "res.config.settings"
    
        qnas_enabled = fields.Boolean(
            string="Enable QNAS Integration",
            config_parameter="pos_split_textbox_20.qnas_enabled",
            default=False,
        )
    
        # Primary QNAS account
        qnas_domain = fields.Char(
            string="QNAS Domain",
            config_parameter="pos_split_textbox_20.qnas_domain",
            default="q9-sport.odoo.com",
        )
    
        qnas_token = fields.Char(
            string="QNAS API Token",
            config_parameter="pos_split_textbox_20.qnas_token",
        )
    
        # Secondary QNAS account
        qnas_domain_2 = fields.Char(
            string="QNAS Secondary Domain",
            config_parameter="pos_split_textbox_20.qnas_domain_2",
            default="q9sport-q9sport-20.odoo.com",
        )
    
        qnas_token_2 = fields.Char(
            string="QNAS Secondary API Token",
            config_parameter="pos_split_textbox_20.qnas_token_2",
        )
    
    
    class ResPartner(models.Model):
        _inherit = "res.partner"
    
        zone_no = fields.Char(string="Zone No")
        street_no = fields.Char(string="Street No")
        building_no = fields.Char(string="Building No")
    
        gps_latitude = fields.Char(string="GPS Latitude", copy=False)
        gps_longitude = fields.Char(string="GPS Longitude", copy=False)
    
        birthdate_date = fields.Date(string="Date of Birth")
    
        location_description_ar = fields.Char(
            string="Geographic Location (Arabic)",
            copy=False,
        )
    
        # ---------------------------------------------------------
        # POS DATA
        # ---------------------------------------------------------
    
        @api.model
        def _load_pos_data_fields(self, config):
            result = super()._load_pos_data_fields(config)
    
            for field_name in (
                "mobile",
                "phone_sanitized",
                "street",
                "zone_no",
                "street_no",
                "building_no",
                "gps_latitude",
                "gps_longitude",
                "birthdate_date",
                "location_description_ar",
            ):
                if (
                    field_name in self._fields
                    and field_name not in result
                ):
                    result.append(field_name)
    
            return result
    
        # ---------------------------------------------------------
        # PHONE NORMALIZATION
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_normalize_phone(self, value):
            value = str(value or "").translate(str.maketrans({
                "٠": "0", "١": "1", "٢": "2", "٣": "3",
                "٤": "4", "٥": "5", "٦": "6", "٧": "7",
                "٨": "8", "٩": "9",
                "۰": "0", "۱": "1", "۲": "2", "۳": "3",
                "۴": "4", "۵": "5", "۶": "6", "۷": "7",
                "۸": "8", "۹": "9",
            }))
    
            digits = re.sub(r"\D", "", value)
    
            return digits[-8:] if len(digits) > 8 else digits
    
        # ---------------------------------------------------------
        # FIND CUSTOMER BY PHONE
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_partner_by_phone(self, phone):
            digits = self._pos_qatar_normalize_phone(phone)
    
            if len(digits) < 8:
                return self.browse()
    
            Partner = self.sudo().with_context(active_test=False)
    
            phone_fields = [
                name for name in ("phone", "mobile")
                if name in Partner._fields
            ]
    
            if not phone_fields:
                return self.browse()
    
            suffix = digits[-4:]
    
            domain = ["|"] * (len(phone_fields) - 1)
            domain += [
                (name, "ilike", suffix)
                for name in phone_fields
            ]
    
            candidates = Partner.search(
                domain,
                order="active desc, id asc",
                limit=10000,
            )
    
            def matches(partner):
                return any(
                    self._pos_qatar_normalize_phone(
                        partner[name] or ""
                    )[-8:] == digits[-8:]
                    for name in phone_fields
                )
    
            matches_list = candidates.filtered(matches)
    
            active_matches = matches_list.filtered("active")
    
            if active_matches:
                matches_list = active_matches
    
            if len(matches_list) > 1:
                exact = matches_list.filtered(
                    lambda partner: any(
                        self._pos_qatar_normalize_phone(
                            partner[name] or ""
                        )[-8:] == digits[-8:]
                        for name in phone_fields
                    )
                )
    
                if len(exact) == 1:
                    matches_list = exact
                else:
                    raise ValidationError(_(
                        "This phone number belongs to more than one customer. "
                        "Please correct the duplicate customer records first."
                    ))
    
            return matches_list[:1]
    
        # ---------------------------------------------------------
        # CUSTOMER PAYLOAD
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_customer_payload(self, partner):
            return {
                "id": partner.id,
                "name": partner.name or "",
                "phone": (
                    partner["mobile"]
                    if "mobile" in partner._fields else False
                ) or partner.phone or "",
                "mobile": (
                    partner["mobile"]
                    if "mobile" in partner._fields else ""
                ) or "",
                "street": partner.street or "",
                "zone_no": partner.zone_no or "",
                "street_no": partner.street_no or "",
                "building_no": partner.building_no or "",
                "gps_latitude": partner.gps_latitude or "",
                "gps_longitude": partner.gps_longitude or "",
                "birthdate_date": (
                    fields.Date.to_string(partner.birthdate_date)
                    if partner.birthdate_date else ""
                ),
                "location_description_ar": (
                    partner.location_description_ar or ""
                ),
            }
    
        # ---------------------------------------------------------
        # ODOO 20 CONFIGURATION READER
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_get_system_parameter(self, key, default=""):
            """
            Odoo 20 uses get_str/get_bool instead of get_param.
            Direct SQL is retained as a safe fallback.
            """
            ICP = self.env["ir.config_parameter"].sudo()
    
            try:
                if key.endswith("_enabled"):
                    return ICP.get_bool(key, default=False)
    
                return ICP.get_str(key, default=default)
    
            except Exception:
                _logger.exception(
                    "QNAS: Could not read system parameter %s",
                    key,
                )
    
                # Safe fallback for environments where typed methods
                # are unavailable.
                self.env.cr.execute(
                    """
                    SELECT value
                    FROM ir_config_parameter
                    WHERE key = %s
                    LIMIT 1
                    """,
                    [key],
                )
    
                result = self.env.cr.fetchone()
    
                return result[0] if result else default
    
        # ---------------------------------------------------------
        # QNAS CONFIGURATION
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_qnas_configuration(self):
    
            enabled = self._pos_qatar_get_system_parameter(
                "pos_split_textbox_20.qnas_enabled",
                False,
            )
    
            token_1 = self._pos_qatar_get_system_parameter(
                "pos_split_textbox_20.qnas_token",
                "",
            )
    
            domain_1 = self._pos_qatar_get_system_parameter(
                "pos_split_textbox_20.qnas_domain",
                "q9-sport.odoo.com",
            )
    
            token_2 = self._pos_qatar_get_system_parameter(
                "pos_split_textbox_20.qnas_token_2",
                "",
            )
    
            domain_2 = self._pos_qatar_get_system_parameter(
                "pos_split_textbox_20.qnas_domain_2",
                "q9sport-q9sport-20.odoo.com",
            )
    
            def normalize_domain(domain):
                domain = str(domain or "").strip()
                domain = re.sub(
                    r"^https?://",
                    "",
                    domain,
                    flags=re.I,
                )
                return domain.rstrip("/")
    
            enabled = (
                enabled is True
                or str(enabled).strip().lower()
                in ("1", "true", "yes", "on")
            )
    
            accounts = []
    
            for domain, token in (
                (domain_1, token_1),
                (domain_2, token_2),
            ):
                domain = normalize_domain(domain)
                token = str(token or "").strip()
    
                if domain and token:
                    if not any(
                        item["domain"] == domain
                        and item["token"] == token
                        for item in accounts
                    ):
                        accounts.append({
                            "domain": domain,
                            "token": token,
                        })
    
            return enabled, accounts
    
        # ---------------------------------------------------------
        # QNAS API REQUEST WITH AUTOMATIC FALLBACK
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_qnas_request(
            self,
            zone_no,
            street_no,
            building_no,
            accounts,
        ):
            """Fetch the street's buildings and select the exact building.
    
            QNAS /get_location was timing out in live tests, while
            /get_buildings/<zone>/<street> returned HTTP 200 with x/y
            coordinates. Never use the first building as a fallback:
            the building number must match exactly.
            """
            url = "https://qnas.qa/get_buildings/%s/%s" % (
                quote(str(zone_no), safe=""),
                quote(str(street_no), safe=""),
            )
    
            errors = []
            building_no = str(building_no or "").strip()
    
            for index, account in enumerate(accounts, start=1):
                domain = account["domain"]
                token = account["token"]
    
                request = Request(
                    url,
                    headers={
                        "X-Token": token,
                        "X-Domain": domain,
                        "Accept": "application/json",
                        "User-Agent": "OdooPOSQatarCustomer/20.0",
                    },
                    method="GET",
                )
    
                try:
                    _logger.info(
                        "QNAS: Trying get_buildings account %s, domain=%s",
                        index,
                        domain,
                    )
    
                    with urlopen(
                        request,
                        timeout=10,
                    ) as response:
                        raw_body = response.read().decode(
                            "utf-8",
                            errors="replace",
                        )
    
                    data = json.loads(raw_body)
    
                    # The tested endpoint returns a list. Also tolerate
                    # common API wrappers without weakening exact matching.
                    buildings = data
                    if isinstance(data, dict):
                        for key in ("data", "buildings", "results"):
                            if isinstance(data.get(key), list):
                                buildings = data[key]
                                break
    
                    if not isinstance(buildings, list):
                        raise ValueError(
                            "QNAS get_buildings returned an unexpected JSON format"
                        )
    
                    for building in buildings:
                        if not isinstance(building, dict):
                            continue
    
                        returned_zone = str(
                            building.get("zone_number", zone_no)
                        ).strip()
                        returned_street = str(
                            building.get("street_number", street_no)
                        ).strip()
                        returned_building = str(
                            building.get("building_number", "")
                        ).strip()
    
                        if (
                            returned_zone == str(zone_no).strip()
                            and returned_street == str(street_no).strip()
                            and returned_building == building_no
                        ):
                            # QNAS uses x=longitude and y=latitude.
                            if building.get("x") is None or building.get("y") is None:
                                raise ValueError(
                                    "QNAS matched the building but returned no x/y coordinates"
                                )
    
                            result = {
                                "latitude": building.get("y"),
                                "longitude": building.get("x"),
                                "building_number": returned_building,
                                "zone_number": returned_zone,
                                "street_number": returned_street,
                            }
    
                            _logger.info(
                                "QNAS: Exact building match found. "
                                "Domain=%s, zone=%s, street=%s, building=%s",
                                domain,
                                returned_zone,
                                returned_street,
                                returned_building,
                            )
                            return result
    
                    # A successful response with no exact match is not a
                    # transport error; still try the secondary account.
                    errors.append(
                        "%s: building %s was not found for zone %s, street %s"
                        % (domain, building_no, zone_no, street_no)
                    )
                    _logger.warning(
                        "QNAS: Exact building not found. Domain=%s, "
                        "zone=%s, street=%s, building=%s",
                        domain,
                        zone_no,
                        street_no,
                        building_no,
                    )
    
                except HTTPError as exc:
                    try:
                        error_body = exc.read().decode(
                            "utf-8",
                            errors="replace",
                        )[:500]
                    except Exception:
                        error_body = ""
    
                    message = "HTTP %s: %s" % (exc.code, exc.reason)
                    _logger.warning(
                        "QNAS account %s HTTP failure. Domain=%s, "
                        "error=%s, response=%s",
                        index,
                        domain,
                        message,
                        error_body,
                    )
                    errors.append("%s: %s" % (domain, message))
    
                except (socket.timeout, TimeoutError):
                    _logger.warning(
                        "QNAS account %s get_buildings timeout. Domain=%s",
                        index,
                        domain,
                    )
                    errors.append("%s: timeout" % domain)
    
                except URLError as exc:
                    _logger.warning(
                        "QNAS account %s connection error. Domain=%s",
                        index,
                        domain,
                        exc_info=True,
                    )
                    errors.append("%s: %s" % (domain, str(exc.reason)))
    
                except json.JSONDecodeError:
                    _logger.warning(
                        "QNAS account %s returned invalid JSON. Domain=%s",
                        index,
                        domain,
                    )
                    errors.append("%s: invalid JSON response" % domain)
    
                except Exception as exc:
                    _logger.exception(
                        "QNAS account %s unexpected error. Domain=%s",
                        index,
                        domain,
                    )
                    errors.append("%s: %s" % (domain, str(exc)))
    
            raise UserError(_(
                "QNAS could not resolve the exact building using "
                "the get_buildings service.\n\nDetails:\n%s"
            ) % "\n".join(errors))
    
        # ---------------------------------------------------------
        # ARABIC ADDRESS FORMAT
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_address_text(self, address):
            """Build a readable Arabic address from reverse-geocoding data."""
            if not isinstance(address, dict):
                return ""
    
            # Keep the most useful geographic levels and avoid repeating
            # the same value when OSM maps two levels to one place name.
            fields_map = (
                ("area", "المنطقة"),
                ("neighborhood", "الحي"),
                ("district", "الحي الإداري"),
                ("road", "الشارع"),
                ("house_number", "رقم المبنى"),
                ("city", "المدينة"),
                ("municipality", "البلدية"),
                ("state", "المحافظة"),
                ("postcode", "الرمز البريدي"),
                ("country", "الدولة"),
            )
            parts = []
            seen = set()
            for key, label in fields_map:
                value = str(address.get(key) or "").strip()
                if value and value not in seen:
                    parts.append("%s: %s" % (label, value))
                    seen.add(value)
    
            if parts:
                return "، ".join(parts)[:1000]
    
            return str(address.get("display_name") or "").strip()[:1000]
    
        @api.model
        def _pos_qatar_extract_coordinates(self, data):
            """Find latitude/longitude in nested QNAS dictionaries or lists."""
            latitude_keys = ("latitude", "lat", "y")
            longitude_keys = ("longitude", "lng", "lon", "long", "x")
    
            def search_payload(value):
                if isinstance(value, dict):
                    normalized = {
                        str(key).strip().lower(): item
                        for key, item in value.items()
                    }
    
                    latitude = next(
                        (
                            normalized[key]
                            for key in latitude_keys
                            if normalized.get(key) is not None
                        ),
                        None,
                    )
                    longitude = next(
                        (
                            normalized[key]
                            for key in longitude_keys
                            if normalized.get(key) is not None
                        ),
                        None,
                    )
    
                    if latitude is not None and longitude is not None:
                        return latitude, longitude
    
                    for child in value.values():
                        result = search_payload(child)
                        if result is not None:
                            return result
    
                elif isinstance(value, list):
                    for child in value:
                        result = search_payload(child)
                        if result is not None:
                            return result
    
                return None
    
            return search_payload(data)
    
        # ---------------------------------------------------------
        # QNAS GEOCODING
        # ---------------------------------------------------------
    
        @api.model
        def pos_qatar_geocode_address(
            self,
            zone_no,
            street_no,
            building_no,
        ):
    
            if not self.env.user.has_group(
                "point_of_sale.group_pos_user"
            ):
                raise AccessError(_(
                    "You are not allowed to resolve POS addresses."
                ))
    
            zone_no = str(zone_no or "").strip()
            street_no = str(street_no or "").strip()
            building_no = str(building_no or "").strip()
    
            if not all((zone_no, street_no, building_no)):
                raise ValidationError(_(
                    "Enter Zone, Street and Building numbers first."
                ))
    
            def is_zero(value):
                digits = re.sub(r"\D", "", value)
                return bool(digits) and int(digits) == 0
    
            if any(is_zero(value) for value in (
                zone_no,
                street_no,
                building_no,
            )):
                return {
                    "latitude": False,
                    "longitude": False,
                    "google_maps_url": False,
                    "waze_url": False,
                    "place_name": _("غير معرف"),
                    "address": {},
                    "verified": False,
                    "not_found": True,
                }
    
            enabled, accounts = (
                self._pos_qatar_qnas_configuration()
            )
    
            if not enabled:
                raise UserError(_(
                    "QNAS integration is disabled. Enable it from "
                    "Settings > Qatar POS > QNAS Geographic Location."
                ))
    
            if not accounts:
                raise UserError(_(
                    "QNAS is not configured. Enter at least one "
                    "QNAS Domain and its matching API Token."
                ))
    
            # Request QNAS with automatic account fallback.
            data = self._pos_qatar_qnas_request(
                zone_no,
                street_no,
                building_no,
                accounts,
            )
    
            if (
                str(data.get("status", "")).lower() == "error"
                or data.get("success") is False
            ):
                return {
                    "latitude": False,
                    "longitude": False,
                    "google_maps_url": False,
                    "waze_url": False,
                    "place_name": _("غير معرف"),
                    "address": {},
                    "verified": False,
                    "not_found": True,
                }
    
            coordinates = self._pos_qatar_extract_coordinates(data)
    
            if not coordinates:
                _logger.error(
                    "QNAS: Response received but GPS coordinates could not "
                    "be extracted. Top-level keys=%s",
                    list(data.keys()),
                )
                raise UserError(_(
                    "QNAS responded, but the returned data does not contain "
                    "recognizable GPS coordinates. Please check the QNAS "
                    "API response in Odoo logs."
                ))
    
            lat, lon = coordinates
    
            try:
                lat = float(lat)
                lon = float(lon)
    
            except (TypeError, ValueError):
                raise UserError(_(
                    "QNAS returned invalid GPS coordinates."
                ))
    
            # QNAS coordinate fields can occasionally arrive with the
            # axes reversed. First test the documented order (lat, lon);
            # if it fails but the swapped pair is inside Qatar, normalize it.
            qatar_lat_min, qatar_lat_max = 24.4, 26.3
            qatar_lon_min, qatar_lon_max = 50.6, 52.1
    
            normal_order_is_qatar = (
                qatar_lat_min <= lat <= qatar_lat_max
                and qatar_lon_min <= lon <= qatar_lon_max
            )
            swapped_order_is_qatar = (
                qatar_lat_min <= lon <= qatar_lat_max
                and qatar_lon_min <= lat <= qatar_lon_max
            )
    
            if not normal_order_is_qatar and swapped_order_is_qatar:
                _logger.warning(
                    "QNAS: Coordinates arrived with reversed axes; "
                    "swapping them. Raw latitude=%s, raw longitude=%s, "
                    "zone=%s, street=%s, building=%s",
                    lat, lon, zone_no, street_no, building_no,
                )
                lat, lon = lon, lat
    
            if not (
                qatar_lat_min <= lat <= qatar_lat_max
                and qatar_lon_min <= lon <= qatar_lon_max
            ):
                _logger.error(
                    "QNAS: Coordinates outside configured Qatar bounds. "
                    "latitude=%s, longitude=%s, zone=%s, street=%s, building=%s",
                    lat, lon, zone_no, street_no, building_no,
                )
                raise UserError(_(
                    "QNAS returned coordinates outside Qatar "
                    "(Latitude: %(lat)s, Longitude: %(lon)s). "
                    "The address was not saved as verified. "
                    "Please check the QNAS response.",
                    lat=lat,
                    lon=lon,
                ))
    
            # Reverse geocoding is optional.
            address = (
                self._pos_qatar_reverse_geocode(lat, lon) or {}
            )
    
            place_name = self._pos_qatar_address_text(address)
    
            if not place_name:
                place_name = (
                    "المنطقة %s، الشارع %s، المبنى %s"
                    % (zone_no, street_no, building_no)
                )
    
            return {
                "latitude": lat,
                "longitude": lon,
    
                "google_maps_url": (
                    "https://www.google.com/maps?q=%s,%s"
                    % (lat, lon)
                ),
    
                "waze_url": (
                    "https://www.waze.com/ul?ll=%s,%s&navigate=yes"
                    % (lat, lon)
                ),
    
                "place_name": place_name,
                "address": address,
                "verified": True,
                "not_found": False,
            }
    
        # ---------------------------------------------------------
        # REVERSE GEOCODING
        # ---------------------------------------------------------
    
        @api.model
        def _pos_qatar_reverse_geocode(
            self,
            latitude,
            longitude,
        ):
            """Resolve GPS coordinates to the fullest available Arabic address."""
            try:
                lat = float(latitude)
                lon = float(longitude)
    
                if not (
                    -90 <= lat <= 90
                    and -180 <= lon <= 180
                ):
                    return False
    
                query = urlencode({
                    "lat": lat,
                    "lon": lon,
                    "format": "jsonv2",
                    "addressdetails": 1,
                    "zoom": 18,
                    "accept-language": "ar",
                    "namedetails": 1,
                })
    
                request = Request(
                    "https://nominatim.openstreetmap.org/reverse?" + query,
                    headers={
                        "User-Agent": "OdooPOSQatarCustomer/20.0",
                        "Accept": "application/json",
                    },
                )
    
                with urlopen(request, timeout=12) as response:
                    data = json.loads(response.read().decode("utf-8"))
    
                raw = data.get("address") or {}
                names = data.get("namedetails") or {}
    
                def first_value(*keys):
                    for key in keys:
                        value = raw.get(key)
                        if value:
                            return str(value).strip()
                    return ""
    
                neighborhood = first_value(
                    "neighbourhood", "quarter", "residential", "suburb"
                )
                district = first_value(
                    "city_district", "district", "borough"
                )
                area = first_value(
                    "suburb", "neighbourhood", "quarter",
                    "city_district", "district", "residential"
                )
                road = first_value(
                    "road", "pedestrian", "residential", "footway",
                    "path", "living_street", "service"
                )
                city = first_value(
                    "city", "town", "village", "hamlet", "municipality"
                )
                municipality = first_value("municipality", "county")
                state = first_value("state", "state_district", "region")
                country = first_value("country")
                house_number = first_value("house_number")
                postcode = first_value("postcode")
    
                # Arabic localized display name is preferred when supplied.
                display_name = (
                    names.get("name:ar")
                    or data.get("display_name")
                    or ""
                )
    
                return {
                    "area": area,
                    "neighborhood": neighborhood,
                    "district": district,
                    "road": road,
                    "city": city,
                    "municipality": municipality,
                    "state": state,
                    "country": country,
                    "house_number": house_number,
                    "postcode": postcode,
                    "display_name": display_name,
                    "latitude": lat,
                    "longitude": lon,
                }
    
            except Exception:
                _logger.warning(
                    "QNAS: Arabic reverse geocoding failed",
                    exc_info=True,
                )
                # Reverse geocoding failure must not invalidate verified QNAS GPS.
                return False
    
        # ---------------------------------------------------------
        # PUBLIC REVERSE GEOCODING
        # ---------------------------------------------------------
    
        @api.model
        def pos_qatar_reverse_geocode(
            self,
            latitude,
            longitude,
        ):
    
            if not self.env.user.has_group(
                "point_of_sale.group_pos_user"
            ):
                raise AccessError(_(
                    "You are not allowed to resolve POS locations."
                ))
    
            address = (
                self._pos_qatar_reverse_geocode(
                    latitude,
                    longitude,
                ) or {}
            )
    
            return {
                **address,
                "formatted_address": (
                    self._pos_qatar_address_text(address)
                ),
            }
    
        # ---------------------------------------------------------
        # FIND CUSTOMER
        # ---------------------------------------------------------
    
        @api.model
        def pos_find_qatar_customer_by_phone(self, phone):
    
            if not self.env.user.has_group(
                "point_of_sale.group_pos_user"
            ):
                raise AccessError(_(
                    "You are not allowed to search POS customers."
                ))
    
            partner = self._pos_qatar_partner_by_phone(phone)
    
            return (
                self._pos_qatar_customer_payload(partner)
                if partner else False
            )
    
        # ---------------------------------------------------------
        # CREATE / UPDATE CUSTOMER
        # ---------------------------------------------------------
    
        @api.model
        def pos_create_or_update_qatar_customer(self, values):
    
            if not self.env.user.has_group(
                "point_of_sale.group_pos_user"
            ):
                raise AccessError(_(
                    "You are not allowed to create POS customers."
                ))
    
            values = values or {}
    
            name = (values.get("name") or "").strip()
            phone = (values.get("phone") or "").strip()
    
            address_text = (
                values.get("street")
                or values.get("address")
                or ""
            ).strip()
    
            zone_no = (
                values.get("zone_no") or ""
            ).strip()
    
            street_no = (
                values.get("street_no") or ""
            ).strip()
    
            building_no = (
                values.get("building_no") or ""
            ).strip()
    
            latitude = (
                values.get("gps_latitude") or ""
            ).strip()
    
            longitude = (
                values.get("gps_longitude") or ""
            ).strip()
    
            birthdate_date = (
                values.get("birthdate_date") or ""
            ).strip()
    
            location_description_ar = (
                values.get("location_description_ar") or ""
            ).strip()
    
            # Required fields.
            if not name or not phone:
                raise ValidationError(_(
                    "Customer name and phone are required."
                ))
    
            if len(
                self._pos_qatar_normalize_phone(phone)
            ) < 8:
                raise ValidationError(_(
                    "Enter a valid Qatar phone number with at least 8 digits."
                ))
    
            if any(
                len(value) > 30
                for value in (
                    zone_no,
                    street_no,
                    building_no,
                )
            ):
                raise ValidationError(_(
                    "Zone, Street and Building numbers must not "
                    "exceed 30 characters."
                ))
    
            lat = lon = False
    
            if latitude or longitude:
    
                if not latitude or not longitude:
                    raise ValidationError(_(
                        "Enter both GPS latitude and longitude, "
                        "or leave both empty."
                    ))
    
                try:
                    lat = float(latitude)
                    lon = float(longitude)
    
                except (TypeError, ValueError):
                    raise ValidationError(_(
                        "GPS coordinates must be valid numbers."
                    ))
    
                if not (
                    -90 <= lat <= 90
                    and -180 <= lon <= 180
                ):
                    raise ValidationError(_(
                        "GPS coordinates are outside the valid range."
                    ))
    
            if birthdate_date:
                try:
                    birthdate_date = fields.Date.to_string(
                        fields.Date.from_string(birthdate_date)
                    )
    
                except (TypeError, ValueError):
                    raise ValidationError(_(
                        "Customer date of birth must be a valid date."
                    ))
    
            def is_zero_number(value):
                digits = re.sub(
                    r"\D",
                    "",
                    str(value or ""),
                )
    
                return bool(digits) and int(digits) == 0
    
            if any(
                is_zero_number(value)
                for value in (
                    zone_no,
                    street_no,
                    building_no,
                )
            ):
                location_description_ar = _("غير معرف")
    
                latitude = ""
                longitude = ""
    
                lat = lon = False
    
            elif lat is not False and lon is not False:
    
                if not location_description_ar:
                    geo = (
                        self._pos_qatar_reverse_geocode(
                            lat,
                            lon,
                        ) or {}
                    )
    
                    location_description_ar = (
                        self._pos_qatar_address_text(geo) or ""
                    )
    
                if not address_text:
                    address_text = location_description_ar
    
            company = self.env.company
    
            Partner = self.sudo().with_company(
                company
            ).with_context(active_test=False)
    
            partner = (
                Partner.browse(
                    int(values.get("partner_id"))
                ).exists()
                if values.get("partner_id")
                else Partner.browse()
            )
    
            if (
                partner
                and partner.company_id
                and partner.company_id != company
            ):
                raise AccessError(_(
                    "This customer belongs to another company."
                ))
    
            if not partner:
                partner = (
                    self._pos_qatar_partner_by_phone(phone)
                    .with_company(company)
                )
    
            country = self.env["res.country"].sudo().search(
                [("code", "=", "QA")],
                limit=1,
            )
    
            if not country:
                raise UserError(_(
                    "Qatar country is not configured in the database."
                ))
    
            # Address fallback.
            fallback_street = ""
    
            if zone_no or street_no or building_no:
                fallback_street = (
                    "Zone %s, Street %s, Building %s"
                    % (
                        zone_no,
                        street_no,
                        building_no,
                    )
                )
    
            fallback_street2 = ""
    
            if zone_no or street_no or building_no:
                fallback_street2 = (
                    "المنطقة %s، الشارع %s، المبنى %s"
                    % (
                        zone_no,
                        street_no,
                        building_no,
                    )
                )
    
            partner_values = {
                "name": name,
                "phone": phone,
                "customer_rank": 1,
                "type": "contact",
                "country_id": country.id,
    
                "zone_no": zone_no or False,
                "street_no": street_no or False,
                "building_no": building_no or False,
    
                "gps_latitude": latitude or False,
                "gps_longitude": longitude or False,
    
                "birthdate_date": birthdate_date or False,
    
                "location_description_ar": (
                    location_description_ar or False
                ),
    
                "street": (
                    address_text
                    or fallback_street
                    or False
                ),
    
                "street2": fallback_street2 or False,
    
                "company_id": False,
                "active": True,
            }
    
            if "mobile" in Partner._fields:
                partner_values["mobile"] = phone
    
            if lat is not False and lon is not False:
                partner_values.update({
                    "partner_latitude": lat,
                    "partner_longitude": lon,
                })
    
            if partner:
                partner.write(partner_values)
                created = False
    
            else:
                partner = Partner.create(partner_values)
                created = True
    
            return {
                **self._pos_qatar_customer_payload(partner),
    
                "country_id": (
                    partner.country_id.id or False
                ),
    
                "created": created,
    
                "message": (
                    _("Customer created successfully")
                    if created
                    else _("Customer details updated successfully")
                ),
            }
