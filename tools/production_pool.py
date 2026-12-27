"""Deterministic planning helpers; quantities are whole finished sets."""
from datetime import datetime
from hashlib import sha256

from .production_list import _recipe_signature


def priority_key(due, confirmed, line_id):
    return (due or datetime.max, confirmed or datetime.max, line_id)


def group_key(kind, mode, instructions, tree, deposit_line=0):
    return sha256(repr((kind, mode, instructions or '', _recipe_signature(tree),
                        deposit_line)).encode()).hexdigest()


def plan_stock(ordered, allocated, free, use_stock):
    remaining = max(0, ordered - allocated)
    available = min(remaining, max(0, int(free))) if use_stock else 0
    return remaining - available, available


def allocate_run(demand, quantity):
    """Demand is already in priority order; allocate a partial run greedily."""
    if quantity < 0 or quantity > sum(amount for _, amount in demand):
        raise ValueError('Production quantity exceeds outstanding demand.')
    result = {}
    for line_id, amount in demand:
        used = min(amount, quantity)
        if used:
            result[line_id] = used
        quantity -= used
        if not quantity:
            break
    return result
