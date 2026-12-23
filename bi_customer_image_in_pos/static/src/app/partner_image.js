/** @odoo-module **/

// avatar_128 is a small file and always exists (initials when the customer has no photo).
// "unique" makes the browser load the new photo once the customer has been edited.
export function getPartnerImageUrl(partner) {
    if (!partner?.id) {
        return "";
    }
    const unique = encodeURIComponent(partner.write_date || "");
    return `/web/image?model=res.partner&field=avatar_128&id=${partner.id}&unique=${unique}`;
}
