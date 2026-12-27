import flet as ft
import chess
import threading
import random
import uuid
import time
import json
import ssl
import urllib.request
import paho.mqtt.client as mqtt
from bot import get_best_bot_move, classify_move
from mobile_graphics import THEMES, THEME_NAMES, get_piece_svg_b64

BROKER = "broker.emqx.io"
TIME_OPTIONS = [0, 1, 3, 5, 10]
VALS = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
APP_VERSION = "1.0"

def piece_img(sym, size):
    return ft.Image(src=f"data:image/svg+xml;base64,{get_piece_svg_b64(sym)}", width=size, height=size, fit=ft.BoxFit.CONTAIN)

def main(page: ft.Page):
    page.title = "Chess Pro"
    page.bgcolor = "#22201E"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 0
    page.window.width = 410
    page.window.height = 740
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.vertical_alignment = ft.MainAxisAlignment.CENTER

    ver_url = "https://github.com"
    apk_url = "https://github.com"

    def check_mobile_update():
        try:
            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(ver_url, headers={"Accept": "application/vnd.github.v3.raw", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
                data = json.loads(r.read().decode("utf-8"))
            new_v = data.get("version", APP_VERSION)
            if new_v != APP_VERSION:
                dlg = ft.AlertDialog(
                    title=ft.Text(f"Доступно обновление {new_v}!"),
                    content=ft.Text("Вышла новая версия Chess Pro для Android."),
                    actions=[
                        ft.TextButton("Позже", on_click=lambda e: page.close(dlg)),
                        ft.Button("Скачать APK", bgcolor="#81B64C", color="#FFFFFF", on_click=lambda e: page.launch_url(apk_url)),
                    ],
                )
                page.open(dlg)
        except Exception:
            pass

    threading.Thread(target=check_mobile_update, daemon=True).start()

    state = {
        "board": chess.Board(),
        "mode": "BOT",
        "bot_level": 1,
        "time_mins": 5,
        "theme": "Chess.com",
        "active_cheats": set(),
        "player_color": chess.WHITE,
        "selected_sq": None,
        "valid_moves": [],
        "last_move": None,
        "hint_move": None,
        "promo_move": None,
        "reviews": [],
        "review_mode": False,
        "review_step": 0,
        "room_code": str(random.randint(10000, 99999)),
        "online_role": "HOST",
        "my_id": str(uuid.uuid4())[:8],
        "mqtt": None,
        "topic": "",
        "waiting": False,
        "bot_thinking": False,
        "w_time": 300.0,
        "b_time": 300.0,
        "running": False,
    }

    # Кэш виджетов 64 клеток для мгновенного обновления без тормозов
    grid_cells = []

    def get_themes_dict():
        d = dict(THEMES)
        if "VIP" in state["active_cheats"]:
            d["Золото VIP"] = ("#FAEBAF", "#B98C2D", "#FFD700")
        return d

    err_txt = ft.Text("", color="#F55F5F", size=12, weight=ft.FontWeight.BOLD)
    cheat_status = ft.Text("", color="#91D75F", size=12)

    mode_seg = ft.SegmentedButton(
        selected={"BOT"},
        segments=[
            ft.Segment(value="BOT", label=ft.Text("Против ИИ", size=12)),
            ft.Segment(value="ONLINE", label=ft.Text("Онлайн", size=12)),
            ft.Segment(value="LOCAL", label=ft.Text("На двоих", size=12)),
        ],
    )

    bot_seg = ft.SegmentedButton(
        selected={"1"},
        segments=[
            ft.Segment(value="0", label=ft.Text("Новичок", size=11)),
            ft.Segment(value="1", label=ft.Text("Любитель", size=11)),
            ft.Segment(value="2", label=ft.Text("Мастер", size=11)),
        ],
    )

    role_seg = ft.SegmentedButton(
        selected={"HOST"},
        segments=[
            ft.Segment(value="HOST", label=ft.Text("Белые", size=11)),
            ft.Segment(value="JOIN", label=ft.Text("Чёрные", size=11)),
        ],
    )

    room_tf = ft.TextField(
        value=state["room_code"], width=105, height=40, text_size=15,
        max_length=5, keyboard_type=ft.KeyboardType.NUMBER,
        text_align=ft.TextAlign.CENTER, content_padding=4, bgcolor="#2A2825",
    )

    online_box = ft.Row([role_seg, room_tf], alignment=ft.MainAxisAlignment.CENTER, visible=False, spacing=8)

    time_seg = ft.SegmentedButton(
        selected={"5"},
        segments=[ft.Segment(value=str(t), label=ft.Text("∞" if t == 0 else f"{t}м", size=11)) for t in TIME_OPTIONS],
    )

    theme_dd = ft.Dropdown(
        value="Chess.com", width=220, text_size=13, content_padding=8,
        options=[ft.dropdown.Option(k) for k in THEME_NAMES],
    )

    cheat_tf = ft.TextField(
        hint_text="СЕКРЕТНЫЙ КОД...", width=180, height=40, text_size=13,
        text_align=ft.TextAlign.CENTER, content_padding=4, bgcolor="#2A2825",
    )
    def apply_cheat(e):
        c = cheat_tf.value.strip().upper()
        valid = {"QUEEN": "Армия ферзей!", "KNIGHT": "Армия коней!", "VIP": "Золото VIP!"}
        if c in valid:
            if c in state["active_cheats"]:
                state["active_cheats"].remove(c)
                cheat_status.value = f"Код {c} отключён"
            else:
                state["active_cheats"].add(c)
                cheat_status.value = f"Активировано: {valid[c]}"
            cheat_tf.value = ""
            theme_dd.options = [ft.dropdown.Option(k) for k in get_themes_dict().keys()]
        else:
            cheat_status.value = "Коды: QUEEN, KNIGHT, VIP"
        page.update()

    def on_mode_change(e):
        m = list(mode_seg.selected)[0]
        state["mode"] = m
        bot_seg.visible = (m == "BOT")
        online_box.visible = (m == "ONLINE")
        page.update()

    mode_seg.on_change = on_mode_change

    top_badge = ft.Text("Ход #1", size=12, color="#C3C0BA", weight=ft.FontWeight.BOLD)
    top_name_txt = ft.Text("Бот", size=13, weight=ft.FontWeight.BOLD, color="#F5F5F5")
    top_cap_row = ft.Row(spacing=1)
    top_clk_txt = ft.Text("05:00", size=15, weight=ft.FontWeight.BOLD, color="#FFFFFF")
    top_clk_box = ft.Container(width=76, height=32, bgcolor="#2C2A27", border_radius=6, alignment=ft.Alignment(0, 0), content=top_clk_txt)

    bot_name_txt = ft.Text("Вы (Белые)", size=13, weight=ft.FontWeight.BOLD, color="#F5F5F5")
    bot_cap_row = ft.Row(spacing=1)
    bot_clk_txt = ft.Text("05:00", size=15, weight=ft.FontWeight.BOLD, color="#FFFFFF")
    bot_clk_box = ft.Container(width=76, height=32, bgcolor="#81B64C", border_radius=6, alignment=ft.Alignment(0, 0), content=bot_clk_txt)

    board_col = ft.Column(spacing=0)
    overlay_box = ft.Container(visible=False)
    coach_box = ft.Container(visible=False)

    def close_net():
        if state["mqtt"]:
            try:
                state["mqtt"].publish(state["topic"], f"{state['my_id']}:LEAVE")
                state["mqtt"].disconnect()
            except Exception:
                pass
            state["mqtt"] = None

    def send_net(msg):
        if state["mqtt"] and state["topic"]:
            state["mqtt"].publish(state["topic"], f"{state['my_id']}:{msg}")

    def calc_acc(color):
        w = {"!!": 100, "★": 100, "✓": 88, "?!": 65, "?": 35, "??": 10}
        vals = [w[r["tag"]] for r in state["reviews"] if r["color"] == color and r["tag"] in w]
        return int(sum(vals) / len(vals)) if vals else 100

    def get_captured(b):
        start = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1}
        w_lost, b_lost, ws, bs = [], [], 0, 0
        for pt, cnt in start.items():
            wc, bc = len(b.pieces(pt, chess.WHITE)), len(b.pieces(pt, chess.BLACK))
            ws += wc * VALS[pt]
            bs += bc * VALS[pt]
            w_lost.extend([chess.Piece(pt, chess.WHITE).symbol()] * max(0, cnt - wc))
            b_lost.extend([chess.Piece(pt, chess.BLACK).symbol()] * max(0, cnt - bc))
        return w_lost, b_lost, ws - bs

    def update_clocks_only():
        is_w = (state["player_color"] == chess.WHITE)
        fmt = lambda s: "∞" if state["time_mins"] == 0 else f"{int(s)//60:02d}:{int(s)%60:02d}"
        top_clk_txt.value = fmt(state["b_time"] if is_w else state["w_time"])
        bot_clk_txt.value = fmt(state["w_time"] if is_w else state["b_time"])

    def update_bars():
        b = chess.Board(state["reviews"][state["review_step"]]["fen"]) if (state["review_mode"] and state["reviews"]) else state["board"]
        is_w = (state["player_color"] == chess.WHITE)
        w_lost, b_lost, diff = get_captured(b)

        top_cap = w_lost if is_w else b_lost
        bot_cap = b_lost if is_w else w_lost
        top_adv = -diff if is_w else diff
        bot_adv = diff if is_w else -diff

        top_cap_row.controls = [piece_img(s, 14) for s in top_cap[:12]] + ([ft.Text(f"+{top_adv}", size=11, color="#B4B2AC")] if top_adv > 0 else [])
        bot_cap_row.controls = [piece_img(s, 14) for s in bot_cap[:12]] + ([ft.Text(f"+{bot_adv}", size=11, color="#B4B2AC")] if bot_adv > 0 else [])
        update_clocks_only()

        top_turn = (b.turn != state["player_color"]) and not state["review_mode"] and not state["waiting"]
        bot_turn = (b.turn == state["player_color"]) and not state["review_mode"] and not state["waiting"]
        top_clk_box.bgcolor = "#81B64C" if top_turn else "#2C2A27"
        bot_clk_box.bgcolor = "#81B64C" if bot_turn else "#2C2A27"

        if state["waiting"]:
            top_badge.value = f"Комната #{state['room_code']}..."
        elif state["review_mode"]:
            top_badge.value = f"Обзор {state['review_step']+1}/{len(state['reviews'])}"
        else:
            top_badge.value = f"Ход #{b.fullmove_number}"
    def show_end_card(title, sub, is_mate):
        w_acc, b_acc = calc_acc(chess.WHITE), calc_acc(chess.BLACK)
        tags = [("!!", "Изумруд"), ("★", "Идеал"), ("✓", "Хорошо"), ("?!", "Неточн."), ("?", "Ошибка"), ("??", "Зевок")]
        stats_rows = []
        for i in range(0, 6, 2):
            c1 = sum(1 for r in state["reviews"] if r["tag"] == tags[i][0])
            c2 = sum(1 for r in state["reviews"] if r["tag"] == tags[i+1][0])
            stats_rows.append(
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_AROUND,
                    controls=[
                        ft.Text(f"{tags[i][0]} {tags[i][1]}: {c1}", size=12, color="#E6E6E6"),
                        ft.Text(f"{tags[i+1][0]} {tags[i+1][1]}: {c2}", size=12, color="#E6E6E6"),
                    ],
                )
            )

        btns = [ft.Button("Анализ с тренером", bgcolor="#2D7DA5", color="#FFFFFF", on_click=start_review)]
        if state["mode"] != "ONLINE":
            btns.append(ft.Button("Ещё раз", bgcolor="#81B64C", color="#FFFFFF", on_click=start_game))

        overlay_box.visible = True
        overlay_box.content = ft.Container(
            bgcolor="#24221F",
            border=ft.Border.all(2, "#EB4141" if is_mate else "#81B64C"),
            border_radius=14,
            padding=14,
            width=320,
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    ft.Text(title, size=28, weight=ft.FontWeight.BOLD, color="#FF5555" if is_mate else "#FFDC50"),
                    ft.Text(sub, size=15, color="#F5F5F5", weight=ft.FontWeight.BOLD),
                    ft.Text(f"Точность: Белые {w_acc}% | Чёрные {b_acc}%", size=12, color="#B4E182"),
                    *stats_rows,
                    ft.Row(btns, alignment=ft.MainAxisAlignment.CENTER, spacing=8),
                ],
            ),
        )

    def start_review(e):
        if not state["reviews"]:
            return
        state["review_mode"] = True
        state["review_step"] = 0
        overlay_box.visible = False
        refresh_board_fast()
        page.update()

    def step_review(delta):
        nxt = state["review_step"] + delta
        if 0 <= nxt < len(state["reviews"]):
            state["review_step"] = nxt
            refresh_board_fast()
            page.update()

    def execute_move(move, from_net=False):
        b_before = state["board"].copy()
        mover = state["board"].turn
        state["board"].push(move)
        state["last_move"] = move
        state["hint_move"] = None
        state["selected_sq"] = None
        state["valid_moves"] = []

        entry = {"move": move, "color": mover, "fen": state["board"].fen(), "tag": "...", "name": "Оценка...", "col": "#787878", "comment": "Тренер анализирует ход..."}
        state["reviews"].append(entry)

        if not from_net and state["mode"] == "ONLINE":
            send_net(move.uci())

        b = state["board"]
        if b.is_checkmate():
            state["running"] = False
            win = "Чёрные победили!" if b.turn == chess.WHITE else "Белые победили!"
            show_end_card("МАТ!", win, True)
        elif b.is_stalemate():
            state["running"] = False
            show_end_card("ПАТ!", "Ничья", False)

        refresh_board_fast()
        page.update()

        def worker_eval():
            time.sleep(0.35)
            res = classify_move(b_before, move)
            r, g, bl = res["color"]
            entry.update({"tag": res["tag"], "name": res["name"], "col": f"#{r:02x}{g:02x}{bl:02x}", "comment": res["comment"]})
            if state["running"] or state["review_mode"]:
                refresh_board_fast()
                page.update()

        threading.Thread(target=worker_eval, daemon=True).start()

        if state["mode"] == "BOT" and b.turn == chess.BLACK and not b.is_game_over():
            state["bot_thinking"] = True
            def bot_job():
                time.sleep(0.15)
                bm = get_best_bot_move(b.copy(), state["bot_level"])
                state["bot_thinking"] = False
                if bm and state["running"]:
                    execute_move(bm, from_net=True)
            threading.Thread(target=bot_job, daemon=True).start()

    def choose_promo(pt):
        if state["promo_move"]:
            m = chess.Move(state["promo_move"].from_square, state["promo_move"].to_square, promotion=pt)
            state["promo_move"] = None
            overlay_box.visible = False
            execute_move(m)

    def on_sq_click(sq):
        b = state["board"]
        if state["waiting"] or state["bot_thinking"] or b.is_game_over() or state["review_mode"] or state["promo_move"]:
            return
        if state["mode"] == "ONLINE" and b.turn != state["player_color"]:
            return
        if state["mode"] == "BOT" and b.turn == chess.BLACK:
            return

        for m in state["valid_moves"]:
            if m.to_square == sq:
                if m.promotion:
                    state["promo_move"] = m
                    syms = ['Q', 'R', 'B', 'N'] if b.turn == chess.WHITE else ['q', 'r', 'b', 'n']
                    pts = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT]
                    overlay_box.visible = True
                    overlay_box.content = ft.Container(
                        bgcolor="#201E1C", border=ft.Border.all(2, "#81B64C"), border_radius=12, padding=10,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.CENTER,
                            controls=[ft.Container(content=piece_img(s, 48), on_click=lambda e, p=pt: choose_promo(p)) for s, pt in zip(syms, pts)],
                        ),
                    )
                    page.update()
                else:
                    execute_move(m)
                return

        p = b.piece_at(sq)
        if p and p.color == b.turn:
            state["selected_sq"] = sq
            state["valid_moves"] = [m for m in b.legal_moves if m.from_square == sq and (m.promotion is None or m.promotion == chess.QUEEN)]
        else:
            state["selected_sq"] = None
            state["valid_moves"] = []
        refresh_board_fast()
        page.update()
    def build_board_grid():
        grid_cells.clear()
        w_avail = (page.width if page.width else 410) - 20
        sq_sz = max(38, min(52, w_avail // 8))
        rows = []
        for idx in range(64):
            stack = ft.Stack([])
            cell = ft.Container(width=sq_sz, height=sq_sz, content=stack)
            grid_cells.append((cell, stack, sq_sz))
            if len(grid_cells) % 8 == 0:
                row_items = [grid_cells[j][0] for j in range(len(grid_cells) - 8, len(grid_cells))]
                rows.append(ft.Row(row_items, spacing=0, alignment=ft.MainAxisAlignment.CENTER))
        board_col.controls = rows

    def refresh_board_fast():
        if not grid_cells:
            build_board_grid()
        update_bars()
        active_rev = state["reviews"][state["review_step"]] if (state["review_mode"] and state["reviews"]) else (state["reviews"][-1] if state["reviews"] else None)
        b = chess.Board(active_rev["fen"]) if (state["review_mode"] and active_rev) else state["board"]
        disp_move = active_rev["move"] if (state["review_mode"] and active_rev) else state["last_move"]

        themes = get_themes_dict()
        light_c, dark_c, high_c = themes[state["theme"]]
        is_w = (state["player_color"] == chess.WHITE)
        valid_targets = {m.to_square: b.is_castling(m) for m in state["valid_moves"]} if not state["review_mode"] else {}
        last_sqs = {disp_move.from_square, disp_move.to_square} if disp_move else set()
        hint_sqs = {state["hint_move"].from_square, state["hint_move"].to_square} if (state["hint_move"] and not state["review_mode"]) else set()
        king_sq = b.king(b.turn) if b.is_check() else None
        is_mate = b.is_checkmate()
        files, ranks = ("abcdefgh" if is_w else "hgfedcba"), ("87654321" if is_w else "12345678")

        for idx in range(64):
            r_idx, c_idx = idx // 8, idx % 8
            r, c = (r_idx if is_w else 7 - r_idx), (c_idx if is_w else 7 - c_idx)
            sq = chess.square(c, 7 - r)
            cell, stack, sq_sz = grid_cells[idx]

            il = (r + c) % 2 == 0
            bg = light_c if il else dark_c
            tc = dark_c if il else light_c
            if sq in last_sqs:
                bg = high_c
            if sq in hint_sqs:
                bg = "#4DA6FF"
            if sq == state["selected_sq"] and not state["review_mode"]:
                bg = "#E6E85C"
            if sq == king_sq:
                bg = "#EB2D2D" if is_mate else "#FFC800"

            items = []
            if c_idx == 0:
                items.append(ft.Container(alignment=ft.Alignment(-0.88, -0.88), content=ft.Text(ranks[r_idx], size=9, weight=ft.FontWeight.BOLD, color=tc)))
            if r_idx == 7:
                items.append(ft.Container(alignment=ft.Alignment(0.88, 0.88), content=ft.Text(files[c_idx], size=9, weight=ft.FontWeight.BOLD, color=tc)))

            p = b.piece_at(sq)
            if p:
                items.append(ft.Container(alignment=ft.Alignment(0, 0), content=piece_img(p.symbol(), sq_sz * 0.86)))

            if sq in valid_targets:
                if valid_targets[sq]:
                    items.append(ft.Container(border=ft.Border.all(3, "#32C3B9"), border_radius=sq_sz // 2, margin=4))
                elif p:
                    items.append(ft.Container(border=ft.Border.all(3, "#CD3737"), border_radius=sq_sz // 2, margin=3))
                else:
                    items.append(ft.Container(alignment=ft.Alignment(0, 0), content=ft.Container(width=11, height=11, bgcolor="#45000000", border_radius=6)))

            if active_rev and disp_move and disp_move.to_square == sq:
                items.append(
                    ft.Container(
                        alignment=ft.Alignment(0.95, -0.95),
                        content=ft.Container(
                            width=16, height=16, bgcolor=active_rev["col"], border_radius=8,
                            border=ft.Border.all(1.5, "#191816"), alignment=ft.Alignment(0, 0),
                            content=ft.Text(active_rev["tag"], size=8, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                        ),
                    )
                )

            cell.bgcolor = bg
            cell.on_click = lambda e, s=sq: on_sq_click(s)
            stack.controls = items

        if state["review_mode"] and active_rev:
            sq_sz = grid_cells[0][2]
            coach_box.visible = True
            coach_box.content = ft.Container(
                bgcolor="#2A2825", border=ft.Border.all(1.5, active_rev["col"]), border_radius=10, padding=8, width=sq_sz * 8,
                content=ft.Column(
                    spacing=4,
                    controls=[
                        ft.Text(f"Тренер: {active_rev['name']}", size=12, weight=ft.FontWeight.BOLD, color=active_rev["col"]),
                        ft.Text(active_rev["comment"], size=11, color="#EBEBEB"),
                        ft.Row(
                            alignment=ft.MainAxisAlignment.END,
                            controls=[
                                ft.OutlinedButton("< Назад", on_click=lambda e: step_review(-1)),
                                ft.OutlinedButton("Вперёд >", on_click=lambda e: step_review(1)),
                            ],
                        ),
                    ],
                ),
            )
        else:
            coach_box.visible = False

    def request_hint(e):
        if state["hint_move"] or state["board"].is_game_over() or state["review_mode"]:
            return
        def w():
            m = get_best_bot_move(state["board"].copy(), 2)
            if m and state["running"]:
                state["hint_move"] = m
                refresh_board_fast()
                page.update()
        threading.Thread(target=w, daemon=True).start()

    def switch_theme(e):
        keys = list(get_themes_dict().keys())
        state["theme"] = keys[(keys.index(state["theme"]) + 1) % len(keys)]
        refresh_board_fast()
        page.update()

    def connect_online():
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except Exception:
            client = mqtt.Client()

        def on_connect(c, u, f, rc, *a):
            c.subscribe(state["topic"])
            if state["online_role"] == "JOIN":
                send_net("JOIN_REQ")

        def on_message(c, u, msg):
            raw = msg.payload.decode("utf-8")
            if ":" not in raw:
                return
            sender, cnt = raw.split(":", 1)
            if sender == state["my_id"]:
                return
            if cnt == "JOIN_REQ" and state["online_role"] == "HOST" and state["waiting"]:
                send_net(f"START_SYNC:{state['time_mins']}")
                state["waiting"] = False
                refresh_board_fast()
                page.update()
            elif cnt.startswith("START_SYNC:") and state["online_role"] == "JOIN" and state["waiting"]:
                tv = int(cnt.split(":")[1])
                state["time_mins"] = tv
                state["w_time"] = state["b_time"] = float(tv * 60)
                state["waiting"] = False
                refresh_board_fast()
                page.update()
            elif cnt == "LEAVE":
                state["running"] = False
                show_end_card("ВЫХОД", "Соперник покинул игру", False)
                close_net()
                page.update()
            else:
                try:
                    m = chess.Move.from_uci(cnt)
                    if m in state["board"].legal_moves:
                        execute_move(m, from_net=True)
                except Exception:
                    pass

        client.on_connect, client.on_message = on_connect, on_message
        try:
            client.connect(BROKER, 1883, 60)
            state["mqtt"] = client
            client.loop_forever()
        except Exception:
            err_txt.value = "Нет интернета!"
            page.update()

    def timer_loop():
        while state["running"]:
            time.sleep(1.0)
            if not state["running"] or state["waiting"] or state["review_mode"] or state["time_mins"] == 0:
                continue
            if state["board"].turn == chess.WHITE:
                state["w_time"] = max(0.0, state["w_time"] - 1.0)
                if state["w_time"] == 0:
                    state["running"] = False
                    show_end_card("ВРЕМЯ!", "Чёрные победили", False)
            else:
                state["b_time"] = max(0.0, state["b_time"] - 1.0)
                if state["b_time"] == 0:
                    state["running"] = False
                    show_end_card("ВРЕМЯ!", "Белые победили", False)
            update_clocks_only()
            page.update()
    def start_game(e):
        if state["mode"] == "ONLINE":
            code = room_tf.value.strip()
            if len(code) != 5 or not code.isdigit():
                err_txt.value = "Код должен быть из 5 цифр!"
                page.update()
                return
            state["room_code"] = code
            state["online_role"] = list(role_seg.selected)[0]
            state["player_color"] = chess.WHITE if state["online_role"] == "HOST" else chess.BLACK
            state["topic"] = f"pychess_by_room_{code}"
            state["waiting"] = True
        else:
            state["player_color"] = chess.WHITE
            state["waiting"] = False

        err_txt.value = ""
        state["board"] = chess.Board()
        if state["mode"] != "ONLINE":
            if "QUEEN" in state["active_cheats"]:
                for sq in range(8, 16):
                    state["board"].set_piece_at(sq, chess.Piece(chess.QUEEN, chess.WHITE))
            elif "KNIGHT" in state["active_cheats"]:
                for sq in range(8, 16):
                    state["board"].set_piece_at(sq, chess.Piece(chess.KNIGHT, chess.WHITE))

        state["bot_level"] = int(list(bot_seg.selected)[0])
        state["time_mins"] = int(list(time_seg.selected)[0])
        state["theme"] = theme_dd.value
        state["w_time"] = state["b_time"] = float(state["time_mins"] * 60)
        state["selected_sq"] = None
        state["valid_moves"] = []
        state["last_move"] = None
        state["hint_move"] = None
        state["promo_move"] = None
        state["reviews"] = []
        state["review_mode"] = False
        state["running"] = True
        overlay_box.visible = False

        is_w = (state["player_color"] == chess.WHITE)
        top_name_txt.value = ("Бот (" + ["Новичок", "Любитель", "Мастер"][state["bot_level"]] + ")") if state["mode"] == "BOT" else ("Соперник" if state["mode"] == "ONLINE" else "Чёрные")
        bot_name_txt.value = "Вы (Белые)" if is_w else ("Вы (Чёрные)" if state["mode"] == "ONLINE" else "Белые")

        build_board_grid()
        lobby_card.visible = False
        game_screen.visible = True
        refresh_board_fast()
        page.update()

        threading.Thread(target=timer_loop, daemon=True).start()
        if state["mode"] == "ONLINE":
            threading.Thread(target=connect_online, daemon=True).start()

    def to_lobby(e):
        state["running"] = False
        close_net()
        game_screen.visible = False
        lobby_card.visible = True
        page.update()

    lobby_card = ft.Container(
        width=365, bgcolor="#23211E", border=ft.Border.all(2, "#3E3B37"), border_radius=18, padding=16,
        content=ft.Column(
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=11,
            controls=[
                ft.Row([piece_img("N", 38), ft.Column([ft.Text("CHESS PRO", size=24, weight=ft.FontWeight.BOLD, color="#FAFAFA"), ft.Text("Онлайн • Бот • На двоих", size=11, color="#9B9892")], spacing=0)], alignment=ft.MainAxisAlignment.CENTER),
                mode_seg,
                bot_seg,
                online_box,
                ft.Divider(height=4, color="#3A3733"),
                ft.Text("Контроль времени", size=12, color="#BDB9B2"),
                time_seg,
                theme_dd,
                ft.Row([cheat_tf, ft.Button("Код", bgcolor="#4673A5", color="#FFFFFF", on_click=apply_cheat)], alignment=ft.MainAxisAlignment.CENTER),
                cheat_status,
                ft.Button("▶  НАЧАТЬ ПАРТИЮ", bgcolor="#81B64C", color="#FFFFFF", width=290, height=48, on_click=start_game),
                err_txt,
            ],
        ),
    )

    game_screen = ft.Column(
        visible=False,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=6,
        controls=[
            ft.Container(
                bgcolor="#191816", padding=6,
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row([
                            ft.Button("Доска", bgcolor="#32302D", color="#FFFFFF", height=30, on_click=switch_theme),
                            ft.Button("Подсказка", bgcolor="#375F91", color="#FFFFFF", height=30, on_click=request_hint),
                        ], spacing=4),
                        top_badge,
                        ft.Row([
                            ft.Button("Заново", bgcolor="#32302D", color="#FFFFFF", height=30, on_click=start_game),
                            ft.Button("Меню", bgcolor="#963737", color="#FFFFFF", height=30, on_click=to_lobby),
                        ], spacing=4),
                    ],
                ),
            ),
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row([ft.Container(bgcolor="#34322E", border_radius=6, padding=2, content=piece_img("k", 28)), ft.Column([top_name_txt, top_cap_row], spacing=1)], spacing=8),
                        top_clk_box,
                    ],
                ),
            ),
            ft.Stack([
                ft.Container(bgcolor="#161513", padding=3, border_radius=6, content=board_col),
                ft.Container(alignment=ft.Alignment(0, 0), content=overlay_box),
            ]),
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row([ft.Container(bgcolor="#34322E", border_radius=6, padding=2, content=piece_img("K", 28)), ft.Column([bot_name_txt, bot_cap_row], spacing=1)], spacing=8),
                        bot_clk_box,
                    ],
                ),
            ),
            coach_box,
        ],
    )

    page.on_resize = lambda e: (build_board_grid(), refresh_board_fast(), page.update()) if game_screen.visible else None
    page.add(lobby_card, game_screen)

ft.run(main)
