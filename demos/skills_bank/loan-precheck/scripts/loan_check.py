#!/usr/bin/env python3
"""贷款预审计算器：算月供（等额本息）和负债收入比，给出预审结论，输出 JSON。

用法：
    python loan_check.py --income 20000 --debt 3000 --amount 200000 --months 36 --rate 4.5
"""

import argparse
import json

LIMIT_TIMES = 20  # 额度上限 = 月收入 × 20
DTI_PASS = 0.5  # 负债收入比 ≤ 50% 通过
DTI_REJECT = 0.7  # 负债收入比 > 70% 拒绝


def monthly_payment(amount: float, months: int, annual_rate: float) -> float:
    """等额本息月供。"""
    r = annual_rate / 100 / 12
    if r == 0:
        return amount / months
    return amount * r * (1 + r) ** months / ((1 + r) ** months - 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="个人消费贷款预审")
    parser.add_argument("--income", type=float, required=True, help="月收入（元）")
    parser.add_argument("--debt", type=float, required=True, help="现有每月还款（元）")
    parser.add_argument("--amount", type=float, required=True, help="申请金额（元）")
    parser.add_argument("--months", type=int, required=True, help="期限（月）")
    parser.add_argument("--rate", type=float, required=True, help="年利率（%）")
    args = parser.parse_args()

    if args.income <= 0 or args.months <= 0:
        parser.error("月收入和期限必须大于 0")

    payment = monthly_payment(args.amount, args.months, args.rate)
    dti = (args.debt + payment) / args.income
    max_amount = args.income * LIMIT_TIMES

    reasons = []
    decision = "通过"
    if args.amount > max_amount:
        decision = "拒绝"
        reasons.append(f"申请金额超过额度上限 {max_amount:.0f} 元（月收入×{LIMIT_TIMES}）")
    if dti > DTI_REJECT:
        decision = "拒绝"
        reasons.append(f"负债收入比 {dti:.1%} 超过 {DTI_REJECT:.0%}")
    elif dti > DTI_PASS:
        if decision != "拒绝":
            decision = "转人工复核"
        reasons.append(f"负债收入比 {dti:.1%} 在 {DTI_PASS:.0%}~{DTI_REJECT:.0%} 之间")
    if not reasons:
        reasons.append(f"金额在额度内，负债收入比 {dti:.1%} 不超过 {DTI_PASS:.0%}")

    print(
        json.dumps(
            {
                "decision": decision,
                "monthly_payment": round(payment, 2),
                "dti_percent": round(dti * 100, 1),
                "max_amount": max_amount,
                "reasons": reasons,
            },
            ensure_ascii=False,
            indent=2,
        ),
    )


if __name__ == "__main__":
    main()
