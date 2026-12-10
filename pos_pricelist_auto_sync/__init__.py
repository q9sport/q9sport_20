from . import models


def post_init_hook(env):
    env['product.pricelist'].sudo()._sync_all_pos_pricelists()
