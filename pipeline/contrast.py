"""Ratio contrast with innings-clustered variance, shared by the chase analysis.

For each batter: log[(runs / expected in group A) / (runs / expected in group B)], where `expected`
is the leave-one-batter-out league mean for the same situation cell. The variance comes from a linearisation of
the ratio estimator with innings as the clusters; A and B are treated as independent.
"""
import numpy as np
import pandas as pd


def loo_expected(f, cell_col, value_col="runs_batter"):
    """Expected value per ball in the cell, league average excluding the batter himself."""
    tot = f.groupby(cell_col)[value_col].agg(["sum", "size"])
    own = f.groupby(["batter_id", cell_col])[value_col].agg(["sum", "size"])
    j = own.join(tot, on=cell_col, rsuffix="_t")
    rate = (j["sum_t"] - j["sum"]) / (j["size_t"] - j["size"]).where(j["size_t"] > j["size"])
    return f.join(rate.rename("exp_rate"), on=["batter_id", cell_col])["exp_rate"]


def contrast(f, in_a, in_b, cluster_col="cluster", min_each=1):
    """f needs columns batter_id, runs_batter, exp_rate, cluster. in_a / in_b are boolean masks."""
    d = f.assign(A=in_a.values, B=in_b.values).dropna(subset=["exp_rate"])
    d["Ra"], d["Ea"] = np.where(d.A, d.runs_batter, 0), np.where(d.A, d.exp_rate, 0.0)
    d["Rb"], d["Eb"] = np.where(d.B, d.runs_batter, 0), np.where(d.B, d.exp_rate, 0.0)
    inn = d.groupby(["batter_id", cluster_col])[["Ra", "Ea", "Rb", "Eb"]].sum().reset_index()
    inn["na"] = d.groupby(["batter_id", cluster_col]).A.sum().values
    inn["nb"] = d.groupby(["batter_id", cluster_col]).B.sum().values
    tot = inn.groupby("batter_id")[["Ra", "Ea", "Rb", "Eb", "na", "nb"]].sum()
    tot = tot[(tot.Ea > 0) & (tot.Eb > 0) & (tot.Ra > 0) & (tot.Rb > 0) & (tot.na >= min_each) & (tot.nb >= min_each)]
    inn = inn.join(tot[["Ra", "Ea", "Rb", "Eb"]], on="batter_id", rsuffix="_t", how="inner")
    ra, rb = inn.Ra_t / inn.Ea_t, inn.Rb_t / inn.Eb_t
    inn["ua"] = ((inn.Ra - ra * inn.Ea) / inn.Ea_t) ** 2
    inn["ub"] = ((inn.Rb - rb * inn.Eb) / inn.Eb_t) ** 2
    var = inn.groupby("batter_id")[["ua", "ub"]].sum()
    k = inn.assign(ka=inn.na > 0, kb=inn.nb > 0).groupby("batter_id")[["ka", "kb"]].sum()
    out = tot.join(var)
    out["dof"] = (k.min(axis=1) - 1).clip(lower=1)
    ra, rb = out.Ra / out.Ea, out.Rb / out.Eb
    out["y"] = np.log(ra / rb)
    out["v"] = out.ua / ra ** 2 + out.ub / rb ** 2
    return out[["na", "nb", "y", "v", "dof"]]
