# -*- coding: utf-8 -*-
"""
三档规模种子数据生成与清洗脚本（Track 1 / 任务A）

规模以订单行(sale_lines)数为准:
    small  =   10,000 行
    medium =  100,000 行
    large  = 1,000,000 行
其余表按固定比例联动放大，保证外键密度与真实业务接近。

用法:
    python gen_seed_data.py --scale small --out ./seed_small.sql
    python gen_seed_data.py --scale large --out ./seed_large.sql --seed 20261126

清洗规则(生成端内建, 另附 audit_seed.sql 做事后校验):
    C1 文本字段去首尾空白、压缩连续空白、剔除控制字符
    C2 金额一律 Decimal 两位小数, 禁止浮点直写
    C3 时间统一 'YYYY-MM-DD HH:MM:SS', 订单时间不早于买家注册时间
    C4 同一订单内商品去重(与 uq_line_order_item 约束对齐)
    C5 库存数量非负、订单行数量 >= 1
"""
import argparse
import random
import re
import string
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from faker import Faker

# ---------------- 规模档位 ----------------
SCALES = {
    #          行数     订单数   买家    商品    供应商  仓库  员工  每员工审计条数
    "small":  dict(lines=10_000,   orders=4_000,   buyers=800,   items=1_000,
                   vendors=60,  depots=4, staff=12, audits_per_staff=25),
    "medium": dict(lines=100_000,  orders=40_000,  buyers=6_000, items=5_000,
                   vendors=150, depots=6, staff=30, audits_per_staff=40),
    "large":  dict(lines=1_000_000, orders=400_000, buyers=50_000, items=20_000,
                   vendors=400, depots=8, staff=60, audits_per_staff=60),
}

NOW = datetime(2026, 11, 26, 12, 0, 0)   # 固定基准时刻, 保证可复现
ORDER_WINDOW_DAYS = 540                 # 订单分布在近 18 个月
CTRL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
MULTI_SPACE = re.compile(r"\s+")
INSERT_BATCH = 2000                     # 每条 INSERT 携带的最大行数

CATEGORY_SEED = [
    ("Audio", "headphones, speakers and accessories"),
    ("Computing", "laptops, peripherals and components"),
    ("Home", "kitchen and household goods"),
    ("Outdoor", "camping and hiking gear"),
    ("Office", "stationery and furniture"),
    ("Wearables", "watches and fitness bands"),
    ("Gaming", "consoles and accessories"),
    ("Lighting", "lamps and smart bulbs"),
    ("Storage", "drives, cards and NAS"),
    ("Networking", "routers, switches and cables"),
    ("Photography", "cameras and lenses"),
    ("Tools", "hand and power tools"),
]


def clean_text(value: str) -> str:
    """C1: 控制字符剔除 + 空白规整"""
    value = CTRL_CHARS.sub(" ", value)
    return MULTI_SPACE.sub(" ", value).strip()


def sql_str(value) -> str:
    if value is None:
        return "NULL"
    text = clean_text(str(value)).replace("\\", "\\\\").replace("'", "''")
    return f"'{text}'"


def sql_dt(value: datetime) -> str:
    return "'" + value.strftime("%Y-%m-%d %H:%M:%S") + "'"


def money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01")))


class ChunkWriter:
    """按批拼装多行 INSERT, 控制单语句体积"""

    def __init__(self, fh, table: str, columns: str):
        self.fh, self.table, self.columns = fh, table, columns
        self.rows, self.count = [], 0

    def add(self, values_sql: str):
        self.rows.append(values_sql)
        if len(self.rows) >= INSERT_BATCH:
            self.flush()

    def flush(self):
        if not self.rows:
            return
        self.fh.write(f"INSERT INTO {self.table} ({self.columns}) VALUES\n")
        self.fh.write(",\n".join(self.rows))
        self.fh.write(";\n")
        self.count += len(self.rows)
        self.rows = []


def weighted_order_time(rng: random.Random) -> datetime:
    """近月订单权重更高, 模拟业务增长; 保留淡季波动"""
    day = int(rng.triangular(0, ORDER_WINDOW_DAYS, 0))  # 众数在 0 => 近期偏多
    base = NOW - timedelta(days=day)
    return base.replace(hour=rng.randint(7, 23), minute=rng.randint(0, 59),
                        second=rng.randint(0, 59))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", choices=SCALES, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261126)
    args = ap.parse_args()

    cfg = SCALES[args.scale]
    rng = random.Random(args.seed)
    fake = Faker("en_US")
    Faker.seed(args.seed)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fh = out_path.open("w", encoding="utf-8", newline="\n")
    fh.write("SET NAMES utf8mb4;\nUSE depot_sales;\n"
             "SET FOREIGN_KEY_CHECKS=0;\nSET UNIQUE_CHECKS=0;\n")

    # ---------- 仓库 ----------
    w = ChunkWriter(fh, "depots",
                    "depot_id,depot_code,depot_name,location,opened_on")
    depot_codes = []
    for did in range(1, cfg["depots"] + 1):
        code = f"DP{did:03d}"
        depot_codes.append(code)
        opened = NOW - timedelta(days=rng.randint(400, 1100))
        w.add(f"({did},{sql_str(code)},{sql_str(fake.city() + ' Depot')},"
              f"{sql_str(fake.street_address())},"
              f"{sql_str(opened.date().isoformat())})")
    w.flush()

    # ---------- 员工与审计 ----------
    w = ChunkWriter(fh, "staff_accounts",
                    "staff_id,login_name,email,password_hash,account_role,"
                    "depot_id,enabled")
    placeholder_hash = "$2b$12$" + "".join(
        rng.choice(string.ascii_letters + string.digits + "./")
        for _ in range(53))
    for sid in range(1, cfg["staff"] + 1):
        role = "manager" if sid == 1 else "operator"
        depot = 1 if sid == 1 else rng.randint(1, cfg["depots"])
        w.add(f"({sid},{sql_str('staff' + str(sid).zfill(4))},"
              f"{sql_str(f'staff{sid}@depot.example')},"
              f"{sql_str(placeholder_hash)},{sql_str(role)},{depot},1)")
    w.flush()

    w = ChunkWriter(fh, "session_audit",
                    "staff_id,signed_in_at,client_ip,client_agent")
    for sid in range(1, cfg["staff"] + 1):
        for _ in range(cfg["audits_per_staff"]):
            t = NOW - timedelta(days=rng.randint(0, 90),
                                hours=rng.randint(0, 23),
                                minutes=rng.randint(0, 59))
            ip = f"10.{rng.randint(0, 30)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
            w.add(f"({sid},{sql_dt(t)},{sql_str(ip)},"
                  f"{sql_str(fake.user_agent()[:200])})")
    w.flush()

    # ---------- 供应商 / 品类 / 买家 ----------
    w = ChunkWriter(fh, "vendors",
                    "vendor_id,vendor_name,contact_person,contact_email,contact_phone")
    for vid in range(1, cfg["vendors"] + 1):
        w.add(f"({vid},{sql_str(fake.company())},{sql_str(fake.name())},"
              f"{sql_str(fake.company_email())},{sql_str(fake.phone_number()[:40])})")
    w.flush()

    w = ChunkWriter(fh, "item_categories", "category_id,category_name,remarks")
    for cid, (name, remark) in enumerate(CATEGORY_SEED, start=1):
        w.add(f"({cid},{sql_str(name)},{sql_str(remark)})")
    w.flush()

    w = ChunkWriter(fh, "buyers",
                    "buyer_id,full_name,email,phone,ship_address,registered_at")
    buyer_reg = []
    for bid in range(1, cfg["buyers"] + 1):
        reg = NOW - timedelta(days=rng.randint(30, ORDER_WINDOW_DAYS + 120))
        buyer_reg.append(reg)
        w.add(f"({bid},{sql_str(fake.name())},"
              f"{sql_str(f'buyer{bid}@mail.example')},"
              f"{sql_str(fake.phone_number()[:40])},"
              f"{sql_str(fake.address().replace(chr(10), ', ')[:255])},"
              f"{sql_dt(reg)})")
    w.flush()

    # ---------- 商品与库存 ----------
    item_price, item_cat = [], []
    w = ChunkWriter(fh, "items",
                    "item_id,sku,item_name,category_id,vendor_id,list_price,discontinued")
    adjectives = ["Prime", "Ultra", "Compact", "Pro", "Lite", "Max", "Core",
                  "Flex", "Nova", "Aero", "Terra", "Lumen"]
    nouns = ["Adapter", "Kit", "Module", "Stand", "Cable", "Dock", "Sensor",
             "Panel", "Mount", "Hub", "Case", "Charger"]
    for iid in range(1, cfg["items"] + 1):
        name = (f"{rng.choice(adjectives)} {rng.choice(nouns)} "
                f"{rng.randint(100, 999)}")
        price = Decimal(rng.randint(500, 120_000)) / 100     # C2
        cid = rng.randint(1, len(CATEGORY_SEED))
        vid = rng.randint(1, cfg["vendors"])
        item_price.append(price)
        item_cat.append(cid)
        disc = 1 if rng.random() < 0.04 else 0
        w.add(f"({iid},{sql_str(f'SKU{iid:07d}')},{sql_str(name)},{cid},{vid},"
              f"{money(price)},{disc})")
    w.flush()

    w = ChunkWriter(fh, "stock_levels",
                    "depot_id,item_id,qty_on_hand,reorder_point")
    stock_pairs = {}
    for iid in range(1, cfg["items"] + 1):
        home = (iid % cfg["depots"]) + 1
        depots_for_item = {home}
        if rng.random() < 0.35:      # 35% 商品双仓存放
            depots_for_item.add(rng.randint(1, cfg["depots"]))
        stock_pairs[iid] = sorted(depots_for_item)
        for d in stock_pairs[iid]:
            qty = max(0, int(rng.gauss(120, 90)))            # C5
            w.add(f"({d},{iid},{qty},{rng.choice([10, 20, 30, 50])})")
    w.flush()

    # ---------- 订单 ----------
    order_depot, order_time = [], []
    w = ChunkWriter(fh, "sale_orders",
                    "order_id,buyer_id,fulfilled_by,ordered_at,order_state")
    for oid in range(1, cfg["orders"] + 1):
        bid = rng.randint(1, cfg["buyers"])
        t = weighted_order_time(rng)
        if t < buyer_reg[bid - 1]:                           # C3
            t = buyer_reg[bid - 1] + timedelta(days=rng.randint(0, 30),
                                              hours=rng.randint(0, 12))
            if t > NOW:
                t = NOW - timedelta(minutes=rng.randint(1, 600))
        depot = rng.randint(1, cfg["depots"])
        state = rng.choices(
            ["placed", "paid", "shipped", "closed", "void"],
            weights=[10, 18, 22, 44, 6])[0]
        order_depot.append(depot)
        order_time.append(t)
        w.add(f"({oid},{bid},{depot},{sql_dt(t)},{sql_str(state)})")
    w.flush()

    # ---------- 订单行: 精确凑满目标行数 ----------
    target = cfg["lines"]
    n_orders = cfg["orders"]
    per_order = [1] * n_orders
    remaining = target - n_orders
    if remaining < 0:
        raise SystemExit("目标行数小于订单数, 档位配置有误")
    # 先随机撒剩余行数, 每单上限 6 行
    while remaining > 0:
        oid = rng.randrange(n_orders)
        room = 6 - per_order[oid]
        if room <= 0:
            continue
        take = min(room, remaining, rng.randint(1, 3))
        per_order[oid] += take
        remaining -= take

    w = ChunkWriter(fh, "sale_lines",
                    "line_id,order_id,item_id,qty,unit_price")
    line_id = 0
    for oid in range(1, n_orders + 1):
        depot = order_depot[oid - 1]
        # 候选商品: 优先发货仓有库存的商品, 无则全库任选(跨仓调拨场景)
        picked = set()
        attempts = 0
        while len(picked) < per_order[oid - 1] and attempts < 60:
            attempts += 1
            iid = rng.randint(1, cfg["items"])
            if iid in picked:                              # C4
                continue
            picked.add(iid)
        for iid in sorted(picked):
            line_id += 1
            qty = rng.randint(1, 8)                        # C5
            base = item_price[iid - 1]
            # 成交价围绕标价小幅浮动(折扣/涨价), 与现价解耦
            factor = Decimal(str(rng.choice([0.85, 0.9, 0.95, 1.0, 1.0, 1.05])))
            unit = (base * factor).quantize(Decimal("0.01"))
            w.add(f"({line_id},{oid},{iid},{qty},{money(unit)})")
    w.flush()

    fh.write("SET FOREIGN_KEY_CHECKS=1;\nSET UNIQUE_CHECKS=1;\n")
    fh.close()
    print(f"[{args.scale}] 生成完成: {out_path}")
    print(f"  订单 {n_orders:,} / 订单行 {line_id:,} / 商品 {cfg['items']:,}"
          f" / 买家 {cfg['buyers']:,}")


if __name__ == "__main__":
    main()
