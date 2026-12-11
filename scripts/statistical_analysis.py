
"""Module 7: Assumption-First Statistical Analysis & Hypothesis Testing."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import ensure_dir, load_settings, safe_json_dump, to_json_safe
from exploratory_analysis import _filter_analytical_columns
from inspect_dataset import ingest_file


def _check_normality(arr: np.ndarray) -> tuple[bool, dict[str, Any]]:
    """Check approximate normality using Shapiro-Wilk or D'Agostino-Pearson."""
    n = len(arr)

    if n < 8:
        return False, {
            "test": "insufficient_n",
            "n": n,
            "p_value": None,
            "normal_assumed": False,
        }

    if np.std(arr) == 0:
        return False, {
            "test": "zero_variance",
            "n": n,
            "p_value": None,
            "normal_assumed": False,
        }

    if n <= 5000:
        stat, p = stats.shapiro(arr)
        return bool(p >= 0.05), {
            "test": "shapiro_wilk",
            "n": n,
            "statistic": float(stat),
            "p_value": float(p),
            "normal_assumed": bool(p >= 0.05),
        }

    stat, p = stats.normaltest(arr)

    return bool(p >= 0.05), {
        "test": "dagostino_pearson",
        "n": n,
        "statistic": float(stat),
        "p_value": float(p),
        "normal_assumed": bool(p >= 0.05),
    }


def _cohens_d(g1: np.ndarray, g2: np.ndarray) -> float | None:
    n1, n2 = len(g1), len(g2)

    if n1 < 2 or n2 < 2:
        return None

    s1 = np.var(g1, ddof=1)
    s2 = np.var(g2, ddof=1)

    pooled = math.sqrt(
        ((n1 - 1) * s1 + (n2 - 1) * s2)
        / max(n1 + n2 - 2, 1)
    )

    return (
        float((np.mean(g1) - np.mean(g2)) / pooled)
        if pooled > 0
        else 0.0
    )


def _welch_ci_95(
    g1: np.ndarray,
    g2: np.ndarray,
) -> tuple[float, float] | None:
    n1, n2 = len(g1), len(g2)

    if n1 < 2 or n2 < 2:
        return None

    v1 = np.var(g1, ddof=1)
    v2 = np.var(g2, ddof=1)

    se = math.sqrt(v1 / n1 + v2 / n2)
    diff = float(np.mean(g1) - np.mean(g2))

    if se == 0:
        return diff, diff

    df_num = (v1 / n1 + v2 / n2) ** 2

    df_den = (
        ((v1 / n1) ** 2) / (n1 - 1)
        + ((v2 / n2) ** 2) / (n2 - 1)
    )

    df = df_num / df_den if df_den > 0 else n1 + n2 - 2
    t_crit = float(stats.t.ppf(0.975, df))

    return (
        diff - t_crit * se,
        diff + t_crit * se,
    )


def compare_two_groups(
    g1: np.ndarray,
    g2: np.ndarray,
    group1_name: str,
    group2_name: str,
    metric: str,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Run assumption-checked two-group comparison."""

    n1, n2 = len(g1), len(g2)

    if n1 < 5 or n2 < 5:
        return {
            "comparison": (
                f"{metric}: {group1_name} (n={n1}) "
                f"vs {group2_name} (n={n2})"
            ),
            "status": "skipped_insufficient_data",
            "reason": "Minimum 5 observations per group required.",
        }

    norm1, norm1_info = _check_normality(g1)
    norm2, norm2_info = _check_normality(g2)

    lev_stat, lev_p = stats.levene(g1, g2)
    equal_var = bool(lev_p >= 0.05)

    if norm1 and norm2:
        t_stat, p_val = stats.ttest_ind(
            g1,
            g2,
            equal_var=equal_var,
        )

        test_name = (
            "Student's independent t-test"
            if equal_var
            else "Welch's independent t-test"
        )

        rationale = (
            "Both groups pass normality checks and Levene's "
            "test indicates equal variances."
            if equal_var
            else
            "Both groups pass normality checks, but Levene's "
            "test suggests unequal variances; selected Welch's t-test."
        )

        eff_name = "cohens_d"
        eff_val = _cohens_d(g1, g2)
        ci = _welch_ci_95(g1, g2)

    else:
        u_stat, p_val = stats.mannwhitneyu(
            g1,
            g2,
            alternative="two-sided",
        )

        test_name = "Mann-Whitney U test (non-parametric)"

        rationale = (
            "Normality assumption violated in at least one group; "
            "selected non-parametric Mann-Whitney U test."
        )

        t_stat = u_stat
        eff_name = "rank_biserial_r"

        eff_val = float(
            1.0 - (2.0 * u_stat) / (n1 * n2)
        )

        ci = _welch_ci_95(g1, g2)

    return {
        "comparison_type": "two_group",
        "metric": metric,
        "groups": [group1_name, group2_name],
        "sample_sizes": {
            group1_name: n1,
            group2_name: n2,
        },
        "group_means": {
            group1_name: float(np.mean(g1)),
            group2_name: float(np.mean(g2)),
        },
        "group_medians": {
            group1_name: float(np.median(g1)),
            group2_name: float(np.median(g2)),
        },
        "assumptions": {
            "normality_group1": norm1_info,
            "normality_group2": norm2_info,
            "levene_p": float(lev_p),
            "equal_variance_assumed": equal_var,
        },
        "test_selected": test_name,
        "selection_rationale": rationale,
        "statistic": float(t_stat),
        "p_value": float(p_val),
        "significant_at_alpha": bool(p_val < alpha),
        "effect_size_name": eff_name,
        "effect_size": (
            float(eff_val)
            if eff_val is not None
            else None
        ),
        "mean_diff_95ci": (
            [round(ci[0], 4), round(ci[1], 4)]
            if ci
            else None
        ),
        "p_value_note": (
            "p-value is the probability of observing a statistic "
            "at least this extreme assuming the null hypothesis "
            "is true. It is NOT the probability that the null is true."
        ),
    }


def compare_multi_groups(
    groups_dict: dict[str, np.ndarray],
    metric: str,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Run assumption-checked multi-group comparison."""

    valid_groups = {
        k: v
        for k, v in groups_dict.items()
        if len(v) >= 5
    }

    if len(valid_groups) < 3:
        return {
            "comparison_type": "multi_group",
            "metric": metric,
            "status": "skipped_insufficient_data",
            "reason": "Fewer than 3 groups with n >= 5.",
        }

    arrays = list(valid_groups.values())

    all_normal = all(
        _check_normality(a)[0]
        for a in arrays
    )

    _, lev_p = stats.levene(*arrays)
    equal_var = bool(lev_p >= 0.05)

    if all_normal and equal_var:
        stat, p_val = stats.f_oneway(*arrays)

        test_name = "One-way ANOVA"

        rationale = (
            "All groups pass normality and Levene's "
            "homogeneity-of-variance test."
        )

        grand_mean = float(
            np.mean(np.concatenate(arrays))
        )

        ss_between = sum(
            len(a) * (
                (float(np.mean(a)) - grand_mean) ** 2
            )
            for a in arrays
        )

        ss_total = sum(
            float(np.sum((a - grand_mean) ** 2))
            for a in arrays
        )

        eff_name = "eta_squared"
        eff_val = (
            float(ss_between / ss_total)
            if ss_total > 0
            else 0.0
        )

    else:
        stat, p_val = stats.kruskal(*arrays)

        test_name = "Kruskal-Wallis H test (non-parametric)"

        rationale = (
            "Normality or homogeneity of variance assumption "
            "not met; selected Kruskal-Wallis."
        )

        n_total = sum(len(a) for a in arrays)
        k = len(arrays)

        eff_name = "epsilon_squared"
        eff_val = (
            float((stat - k + 1) / (n_total - k))
            if n_total > k
            else 0.0
        )

    return {
        "comparison_type": "multi_group",
        "metric": metric,
        "sample_sizes": {
            k: int(len(v))
            for k, v in valid_groups.items()
        },
        "assumptions": {
            "all_groups_normal": all_normal,
            "levene_p": float(lev_p),
        },
        "test_selected": test_name,
        "selection_rationale": rationale,
        "statistic": float(stat),
        "p_value": float(p_val),
        "significant_at_alpha": bool(p_val < alpha),
        "effect_size_name": eff_name,
        "effect_size": max(0.0, eff_val),
    }


def categorical_association_test(
    s1: pd.Series,
    s2: pd.Series,
    col1: str,
    col2: str,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Run Chi-square or Fisher's exact test with Cramér's V."""

    ct = pd.crosstab(s1, s2)

    if (
        ct.shape[0] < 2
        or ct.shape[1] < 2
        or ct.values.sum() < 10
    ):
        return {
            "comparison_type": "categorical_association",
            "columns": [col1, col2],
            "status": "skipped_insufficient_data",
        }

    chi2, p_val, dof, expected = stats.chi2_contingency(
        ct.values
    )

    pct_ge5 = float((expected >= 5).mean())
    n = int(ct.values.sum())

    min_dim = min(
        ct.shape[0] - 1,
        ct.shape[1] - 1,
    )

    cramers_v = (
        float(math.sqrt(chi2 / (n * max(min_dim, 1))))
        if n > 0
        else 0.0
    )

    if ct.shape == (2, 2) and pct_ge5 < 1.0:
        odds, p_val = stats.fisher_exact(ct.values)

        return {
            "comparison_type": "categorical_association",
            "columns": [col1, col2],
            "n": n,
            "test_selected": "Fisher's exact test (2x2)",
            "selection_rationale": (
                "Expected cell count < 5 in 2x2 table; "
                "Fisher's exact test used instead of Chi-square."
            ),
            "statistic": float(odds),
            "p_value": float(p_val),
            "significant_at_alpha": bool(p_val < alpha),
            "effect_size_name": "cramers_v",
            "effect_size": cramers_v,
        }

    return {
        "comparison_type": "categorical_association",
        "columns": [col1, col2],
        "n": n,
        "test_selected": "Chi-square test of independence",
        "selection_rationale": (
            f"{pct_ge5:.0%} of expected cells >= 5 "
            "(threshold 80%)."
            if pct_ge5 >= 0.8
            else
            f"Caution: only {pct_ge5:.0%} of expected cells "
            ">= 5; interpret p-value cautiously."
        ),
        "assumptions_met": pct_ge5 >= 0.8,
        "statistic": float(chi2),
        "dof": int(dof),
        "p_value": float(p_val),
        "significant_at_alpha": bool(p_val < alpha),
        "effect_size_name": "cramers_v",
        "effect_size": cramers_v,
    }


# Backward compatibility:
# Existing tests import this old function name.
# Keep it as an alias, but prevent pytest from collecting it.
test_categorical_association = categorical_association_test
test_categorical_association.__test__ = False


def apply_fdr_adjustment(
    tests: list[dict[str, Any]],
    alpha: float = 0.05,
) -> list[dict[str, Any]]:
    """Apply Benjamini-Hochberg FDR adjustment."""

    p_indices = [
        (idx, t["p_value"])
        for idx, t in enumerate(tests)
        if t.get("p_value") is not None
    ]

    m = len(p_indices)

    if m == 0:
        return tests

    p_indices.sort(key=lambda x: x[1])

    prev_adj = 1.0
    adj_map: dict[int, float] = {}

    for rank_rev, (orig_idx, p_val) in enumerate(
        reversed(p_indices)
    ):
        rank = m - rank_rev

        adj = min(
            prev_adj,
            (p_val * m) / rank,
        )

        prev_adj = adj
        adj_map[orig_idx] = adj

    for idx, t in enumerate(tests):
        if idx in adj_map:
            t["p_value_fdr_bh"] = round(
                float(adj_map[idx]),
                6,
            )

            t["significant_after_fdr"] = bool(
                adj_map[idx] < alpha
            )

    return tests


def run_statistical_suite(
    df: pd.DataFrame,
    table_name: str = "main",
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Automatically select and run statistical tests."""

    cfg = settings or load_settings()

    alpha = float(
        cfg.get("analytics", {}).get("alpha", 0.05)
    )

    roles = _filter_analytical_columns(df, cfg)

    measures = roles["measures"][:4]

    dimensions = [
        d
        for d in roles["dimensions"]
        if 2 <= df[d].dropna().nunique() <= 6
    ][:3]

    hypothesis_tests: list[dict[str, Any]] = []
    correlation_tests: list[dict[str, Any]] = []

    # 1. Group comparison tests
    for dim in dimensions:
        for meas in measures:
            sub = df[[dim, meas]].dropna().copy()

            sub[meas] = pd.to_numeric(
                sub[meas],
                errors="coerce",
            )

            sub = sub.dropna()

            grp_names = list(
                sub[dim].astype(str).value_counts().head(6).index
            )

            groups_dict = {
                g: sub.loc[
                    sub[dim].astype(str) == g,
                    meas,
                ].to_numpy(dtype=float)
                for g in grp_names
            }

            if len(groups_dict) == 2:
                gkeys = list(groups_dict.keys())

                hypothesis_tests.append(
                    compare_two_groups(
                        groups_dict[gkeys[0]],
                        groups_dict[gkeys[1]],
                        gkeys[0],
                        gkeys[1],
                        meas,
                        alpha,
                    )
                )

            elif len(groups_dict) >= 3:
                hypothesis_tests.append(
                    compare_multi_groups(
                        groups_dict,
                        meas,
                        alpha,
                    )
                )

    # 2. Categorical association tests
    if len(dimensions) >= 2:
        for i in range(len(dimensions)):
            for j in range(i + 1, len(dimensions)):
                d1, d2 = dimensions[i], dimensions[j]
                sub = df[[d1, d2]].dropna()

                if len(sub) >= 10:
                    hypothesis_tests.append(
                        categorical_association_test(
                            sub[d1].astype(str),
                            sub[d2].astype(str),
                            d1,
                            d2,
                            alpha,
                        )
                    )

    # 3. Correlation significance tests
    for i in range(len(measures)):
        for j in range(i + 1, len(measures)):
            m1, m2 = measures[i], measures[j]

            sub = (
                df[[m1, m2]]
                .apply(pd.to_numeric, errors="coerce")
                .dropna()
            )

            if (
                len(sub) >= 10
                and sub[m1].std() > 0
                and sub[m2].std() > 0
            ):
                r, p_r = stats.pearsonr(
                    sub[m1],
                    sub[m2],
                )

                rho, p_rho = stats.spearmanr(
                    sub[m1],
                    sub[m2],
                )

                ci_low, ci_high = None, None

                if abs(r) < 0.9999 and len(sub) > 3:
                    z = np.arctanh(r)
                    se = 1.0 / math.sqrt(len(sub) - 3)

                    ci_low = float(
                        np.tanh(z - 1.96 * se)
                    )

                    ci_high = float(
                        np.tanh(z + 1.96 * se)
                    )

                correlation_tests.append({
                    "variables": [m1, m2],
                    "n": int(len(sub)),
                    "pearson_r": round(float(r), 4),
                    "pearson_p": float(p_r),
                    "pearson_95ci": (
                        [
                            round(ci_low, 4),
                            round(ci_high, 4),
                        ]
                        if ci_low is not None
                        else None
                    ),
                    "spearman_rho": round(float(rho), 4),
                    "spearman_p": float(p_rho),
                    "causation_note": (
                        "Observational correlation does not imply causation."
                    ),
                })

    hypothesis_tests = apply_fdr_adjustment(
        hypothesis_tests,
        alpha,
    )

    return {
        "table_name": table_name,
        "alpha": alpha,
        "multiple_testing_method": (
            "Benjamini-Hochberg FDR across executed hypothesis tests"
        ),
        "hypothesis_tests": hypothesis_tests,
        "correlation_tests": correlation_tests,
    }


def run_statistics(
    input_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Run statistical suite on ingested dataset and save JSON."""

    ing = ingest_file(input_path)

    if (
        ing.get("status") != "ingested"
        or not ing.get("tables")
    ):
        raise RuntimeError(
            f"Cannot run statistics on '{input_path}': "
            f"{ing.get('error', ing.get('status'))}"
        )

    out = ensure_dir(output_dir)
    results: dict[str, Any] = {}

    for tname, df in ing["tables"].items():
        label = (
            tname
            if len(ing["tables"]) > 1
            else Path(input_path).stem
        )

        res = run_statistical_suite(df, label)
        results[label] = res

        safe_json_dump(
            res,
            out / f"statistics_{label}.json",
        )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run assumption-first statistical analysis (Module 7)."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Input dataset path.",
    )

    parser.add_argument(
        "--output-dir",
        default="./stats_out",
        help="Output directory.",
    )

    args = parser.parse_args()

    res = run_statistics(
        args.input,
        args.output_dir,
    )

    print(
        json.dumps(
            to_json_safe(res),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
