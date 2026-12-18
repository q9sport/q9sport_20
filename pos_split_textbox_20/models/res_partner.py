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

QNAS_API_URL = "https://qnas.qa/get_location"
QNAS_CONNECT_TIMEOUT = 30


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
        """Call QNAS using configured accounts in order.

        A transport/HTTP/JSON error or an API-level error on the primary
        account triggers the secondary account. Tokens are never logged.
        """
        url = "%s/%s/%s/%s" % (
            QNAS_API_URL,
            quote(str(zone_no), safe=""),
            quote(str(street_no), safe=""),
            quote(str(building_no), safe=""),
        )

        errors = []
        last_api_error_response = None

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
                    "QNAS: Trying account %s, domain=%s",
                    index,
                    domain,
                )

                with urlopen(
                    request,
                    timeout=QNAS_CONNECT_TIMEOUT,
                ) as response:
                    raw_body = response.read().decode(
                        "utf-8",
                        errors="replace",
                    )

                data = json.loads(raw_body)

                if not isinstance(data, dict):
                    raise ValueError(
                        "QNAS returned a non-object JSON response"
                    )

                api_status = str(
                    data.get("status", "")
                ).strip().lower()
                api_success = data.get("success")

                if api_status == "error" or api_success is False:
                    error_message = (
                        data.get("message")
                        or data.get("error")
                        or data.get("detail")
                        or "QNAS returned an API error"
                    )
                    _logger.warning(
                        "QNAS account %s returned an API error. "
                        "Domain=%s, message=%s",
                        index,
                        domain,
                        str(error_message)[:300],
                    )
                    errors.append(
                        "%s: %s" % (
                            domain,
                            str(error_message)[:200],
                        )
                    )
                    last_api_error_response = data
                    continue

                _logger.info(
                    "QNAS: Response received from domain=%s; "
                    "top-level keys=%s",
                    domain,
                    list(data.keys()),
                )
                return data

            except HTTPError as exc:
                try:
                    error_body = exc.read().decode(
                        "utf-8",
                        errors="replace",
                    )[:500]
                except Exception:
                    error_body = ""

                message = "HTTP %s: %s" % (
                    exc.code,
                    exc.reason,
                )
                _logger.warning(
                    "QNAS account %s HTTP failure. Domain=%s, "
                    "error=%s, response=%s",
                    index,
                    domain,
                    message,
                    error_body,
                )
                errors.append("%s: %s" % (domain, message))

            except (socket.timeout, TimeoutError) as exc:
                _logger.warning(
                    "QNAS account %s connection/read timeout. Domain=%s",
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
                errors.append(
                    "%s: %s" % (domain, str(exc.reason))
                )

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

        # Both accounts may return HTTP 200 but an API-level error.
        # Return the final API response so the caller can distinguish
        # an address-not-found response from a transport failure.
        if last_api_error_response is not None:
            return last_api_error_response

        raise UserError(_(
            "QNAS address service failed after trying all configured "
            "accounts.\n\nDetails:\n%s"
        ) % "\n".join(errors))

    # ---------------------------------------------------------
    # ARABIC ADDRESS FORMAT
    # ---------------------------------------------------------

    @api.model
    def _pos_qatar_address_text(self, address):
        if not isinstance(address, dict):
            return ""

        parts = []

        if address.get("area"):
            parts.append("المنطقة: %s" % address["area"])

        if address.get("road"):
            parts.append("الشارع: %s" % address["road"])

        if address.get("city"):
            parts.append("المدينة: %s" % address["city"])

        if not parts and address.get("display_name"):
            parts.append(address["display_name"])

        return "، ".join(parts)[:500]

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

        if not (24.4 <= lat <= 26.3 and 50.6 <= lon <= 52.1):
            raise UserError(_(
                "QNAS returned coordinates outside Qatar. "
                "The address was not saved as verified."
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
            })

            request = Request(
                "https://nominatim.openstreetmap.org/reverse?"
                + query,
                headers={
                    "User-Agent": (
                        "OdooPOSQatarCustomer/20.0 "
                        "(Arabic reverse geocoding)"
                    ),
                    "Accept": "application/json",
                },
            )

            with urlopen(request, timeout=8) as response:
                data = json.loads(
                    response.read().decode("utf-8")
                )

            raw = data.get("address") or {}

            area = (
                raw.get("neighbourhood")
                or raw.get("suburb")
                or raw.get("quarter")
                or raw.get("city_district")
                or raw.get("district")
                or raw.get("residential")
            )

            road = (
                raw.get("road")
                or raw.get("pedestrian")
                or raw.get("residential")
                or raw.get("footway")
                or raw.get("path")
            )

            city = (
                raw.get("city")
                or raw.get("town")
                or raw.get("village")
                or raw.get("municipality")
                or raw.get("county")
            )

            return {
                "area": area or "",
                "road": road or "",
                "city": city or "",
                "display_name": (
                    data.get("display_name") or ""
                ),
            }

        except Exception:
            _logger.warning(
                "QNAS: Reverse geocoding failed",
                exc_info=True,
            )

            # Reverse geocoding failure must not invalidate
            # verified QNAS coordinates.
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
