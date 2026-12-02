# -*- coding: utf-8 -*-
"""用 matplotlib 绘制 ER 图（crow's foot 记号），输出 er_diagram.png"""
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parent.parent / "er_diagram.png"

ROW = 0.34
HEAD = 0.5

# 表定义: 名称 -> (x, y_top, 宽, 字段列表[(标记, 文本)])
T = {
    "depots": (0.4, 12.4, 3.4, [
        ("PK", "depot_id"), ("UQ", "depot_code"), ("", "depot_name"),
        ("", "location"), ("", "opened_on")]),
    "vendors": (5.2, 12.4, 3.4, [
        ("PK", "vendor_id"), ("", "vendor_name"), ("", "contact_person"),
        ("", "contact_email"), ("", "contact_phone")]),
    "item_categories": (9.8, 12.4, 3.4, [
        ("PK", "category_id"), ("UQ", "category_name"), ("", "remarks")]),
    "buyers": (14.6, 12.4, 3.4, [
        ("PK", "buyer_id"), ("", "full_name"), ("", "email"),
        ("", "phone"), ("", "ship_address"), ("", "registered_at")]),
    "staff_accounts": (0.4, 8.6, 3.4, [
        ("PK", "staff_id"), ("UQ", "login_name"), ("UQ", "email"),
        ("", "password_hash"), ("", "account_role"),
        ("FK", "depot_id"), ("", "enabled")]),
    "items": (7.5, 8.6, 3.4, [
        ("PK", "item_id"), ("UQ", "sku"), ("", "item_name"),
        ("FK", "category_id"), ("FK", "vendor_id"),
        ("", "list_price"), ("", "discontinued")]),
    "sale_orders": (14.6, 8.2, 3.4, [
        ("PK", "order_id"), ("FK", "buyer_id"), ("FK", "fulfilled_by"),
        ("", "ordered_at"), ("", "order_state")]),
    "session_audit": (0.4, 4.6, 3.4, [
        ("PK", "audit_id"), ("FK", "staff_id"), ("", "signed_in_at"),
        ("", "client_ip"), ("", "client_agent")]),
    "stock_levels": (4.6, 4.6, 3.4, [
        ("PK/FK", "depot_id"), ("PK/FK", "item_id"),
        ("", "qty_on_hand"), ("", "reorder_point")]),
    "sale_lines": (10.2, 3.4, 3.4, [
        ("PK", "line_id"), ("FK/UQ", "order_id"), ("FK/UQ", "item_id"),
        ("", "qty"), ("", "unit_price"), ("", "line_total (generated)")]),
}


def box_height(fields):
    return HEAD + ROW * len(fields) + 0.12


def anchor(table, side, row=None):
    x, y, w, fields = T[table]
    h = box_height(fields)
    cy = y - HEAD - ROW * (row + 0.5) if row is not None else y - h / 2
    if side == "L":
        return (x, cy)
    if side == "R":
        return (x + w, cy)
    if side == "T":
        return (x + w / 2, y)
    return (x + w / 2, y - h)


def field_row(table, name):
    return [f[1] for f in T[table][3]].index(name)


fig, ax = plt.subplots(figsize=(19, 14.5), dpi=140)
ax.set_xlim(-0.5, 19.4)
ax.set_ylim(-1.0, 13.9)
ax.axis("off")
ax.set_title("Inventory & Sales System - ER Diagram (v2 schema, crow's foot)",
             fontsize=17, pad=18)

for name, (x, y, w, fields) in T.items():
    h = box_height(fields)
    ax.add_patch(FancyBboxPatch((x, y - h), w, h,
                 boxstyle="round,pad=0.02", fc="#f7f9fc", ec="#33475b", lw=1.4))
    ax.add_patch(FancyBboxPatch((x, y - HEAD), w, HEAD,
                 boxstyle="round,pad=0.02", fc="#33475b", ec="#33475b"))
    ax.text(x + w / 2, y - HEAD / 2, name, ha="center", va="center",
            color="white", fontsize=12, fontweight="bold", family="monospace")
    for i, (tag, text) in enumerate(fields):
        cy = y - HEAD - ROW * (i + 0.5)
        label = f"{tag:6s} {text}" if tag else f"       {text}"
        ax.text(x + 0.14, cy, label, ha="left", va="center",
                fontsize=9.5, family="monospace",
                color="#8a4b08" if "PK" in tag else
                      ("#1a5fb4" if "FK" in tag else "#222"))


def connect(p1, p2, many_at, label, mid=None, label_pos=None):
    pts = [p1] + (mid or []) + [p2]
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color="#5e6c7a", lw=1.5, zorder=1)

    def foot(p, q):
        dx, dy = p[0] - q[0], p[1] - q[1]
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        bx, by = p[0] - dx * 0.32, p[1] - dy * 0.32
        for s in (-0.16, 0, 0.16):
            ax.plot([bx + (-dy) * s, p[0]], [by + dx * s, p[1]],
                    color="#5e6c7a", lw=1.5, zorder=1)

    def one(p, q):
        dx, dy = p[0] - q[0], p[1] - q[1]
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        bx, by = p[0] - dx * 0.22, p[1] - dy * 0.22
        ax.plot([bx - (-dy) * 0.12, bx + (-dy) * 0.12],
                [by - dx * 0.12, by + dx * 0.12],
                color="#5e6c7a", lw=1.8, zorder=1)

    if many_at == 2:
        foot(pts[-1], pts[-2]); one(pts[0], pts[1])
    else:
        foot(pts[0], pts[1]); one(pts[-1], pts[-2])
    if label_pos:
        lx, ly = label_pos
    else:
        lx, ly = (xs[0] + xs[-1]) / 2, (ys[0] + ys[-1]) / 2
    ax.text(lx, ly, label, fontsize=9, color="#5e6c7a",
            ha="center", style="italic",
            bbox=dict(fc="white", ec="none", pad=1.0))


# depots 1 - N staff_accounts（左列竖直）
connect(anchor("depots", "B"), anchor("staff_accounts", "T"), 2, "employs",
        label_pos=(2.7, 9.35))
# staff_accounts 1 - N session_audit
connect(anchor("staff_accounts", "B"), anchor("session_audit", "T"), 2, "logs",
        label_pos=(2.7, 5.1))
# vendors 1 - N items（左上斜线）
connect(anchor("vendors", "B"), (8.4, 8.6), 2, "supplies",
        label_pos=(7.3, 9.5))
# item_categories 1 - N items（右上斜线）
connect(anchor("item_categories", "B"), (10.0, 8.6), 2, "classifies",
        label_pos=(11.2, 9.7))
# items 1 - N stock_levels（items 左侧 -> stock 顶部，折线）
connect(anchor("items", "L", field_row("items", "item_id")),
        anchor("stock_levels", "T"), 2, "stocked as",
        mid=[(6.3, 8.0)], label_pos=(6.0, 6.3))
# depots 1 - N stock_levels（depots 右侧 -> 左走廊 -> stock 左侧）
connect(anchor("depots", "R", field_row("depots", "depot_id")),
        anchor("stock_levels", "L", 0), 2, "holds",
        mid=[(4.2, 11.9), (4.2, 4.0)], label_pos=(4.2, 7.0))
# buyers 1 - N sale_orders（右列竖直）
connect(anchor("buyers", "B"), anchor("sale_orders", "T"), 2, "places",
        label_pos=(16.9, 9.1))
# depots 1 - N sale_orders（顶部走廊绕行, fulfilled_by）
connect(anchor("depots", "T"),
        anchor("sale_orders", "R", field_row("sale_orders", "fulfilled_by")),
        2, "fulfills",
        mid=[(2.1, 13.3), (18.7, 13.3), (18.7, 6.9)],
        label_pos=(9.5, 13.3))
# sale_orders 1 - N sale_lines（orders 底部 -> 右走廊 -> lines 右侧）
connect(anchor("sale_orders", "B"),
        anchor("sale_lines", "R", field_row("sale_lines", "order_id")),
        2, "contains",
        mid=[(16.3, 2.3)], label_pos=(15.0, 2.3))
# items 1 - N sale_lines（items 底部 -> lines 顶部斜线）
connect(anchor("items", "B"), anchor("sale_lines", "T"), 2, "sold in",
        label_pos=(10.9, 4.6))

ax.text(0.4, -0.7,
        "PK = primary key   FK = foreign key   UQ = unique   "
        "crow's foot = many side   | = one side",
        fontsize=10, color="#555")
fig.tight_layout()
fig.savefig(OUT, bbox_inches="tight")
print("saved:", OUT)
