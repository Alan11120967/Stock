#!/usr/bin/env python3
"""
Stock Game Online Server - 股票游戏联机服务器
"""

import socket
import os

def check_deps():
    """检查并安装依赖"""
    missing = []
    
    try:
        import flask
    except ImportError:
        missing.append('flask')
    
    try:
        import websockets
    except ImportError:
        missing.append('websockets')
    
    if missing:
        print(f"正在安装依赖: {', '.join(missing)}")
        import subprocess
        subprocess.check_call(['pip', 'install'] + missing)
        print("依赖安装完成!\n")

check_deps()

import asyncio
import json
import math
import random
import threading
from datetime import datetime, timedelta
from typing import Dict, Set, Optional
import websockets
from websockets.server import serve as ws_serve
from flask import Flask

HOST = "0.0.0.0"
WS_PORT = 8765
HTTP_PORT = 8080

app = Flask(__name__)
app_config = {'local_ip': None}

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

@app.route('/')
@app.route('/room/<room_id>')
def index(room_id=None):
    base = os.path.dirname(os.path.abspath(__file__))
    html_path = os.path.join(base, "stock-game.html")
    
    if not os.path.exists(html_path):
        return "<h1>找不到 stock-game.html</h1><p>请放在同目录</p>", 404
    
    with open(html_path, encoding='utf-8') as f:
        html = f.read()
    
    if room_id:
        ip = app_config['local_ip']
        auto_join = f'<script>setTimeout(function(){{var i=document.getElementById("server-address");if(i)i.value="{ip}:{WS_PORT}";setTimeout(function(){{var b=document.getElementById("join-room-btn");if(b)b.click();}},200);}},100);</script>'
        html = html.replace('</body>', auto_join + '</body>')
    
    return html

# 股票定义（与服务端共享）
STOCK_DEFS = [
    {"code": "BRK.B", "name": "伯克希尔B", "basePrice": 275, "volatility": 0.012, "drift": 0.00012},
    {"code": "JNJ", "name": "强生", "basePrice": 155, "volatility": 0.015, "drift": 0.0001},
    {"code": "PG", "name": "宝洁", "basePrice": 162, "volatility": 0.016, "drift": 0.0001},
    {"code": "KO", "name": "可口可乐", "basePrice": 62, "volatility": 0.014, "drift": 0.00008},
    {"code": "WMT", "name": "沃尔玛", "basePrice": 68, "volatility": 0.018, "drift": 0.0001},
    {"code": "JPM", "name": "摩根大通", "basePrice": 198, "volatility": 0.022, "drift": 0.00012},
    {"code": "V", "name": "Visa", "basePrice": 278, "volatility": 0.02, "drift": 0.00015},
    {"code": "MA", "name": "万事达", "basePrice": 458, "volatility": 0.022, "drift": 0.00015},
    {"code": "AAPL", "name": "苹果", "basePrice": 185, "volatility": 0.025, "drift": 0.0002},
    {"code": "MSFT", "name": "微软", "basePrice": 378, "volatility": 0.022, "drift": 0.00025},
    {"code": "HD", "name": "家得宝", "basePrice": 345, "volatility": 0.024, "drift": 0.00018},
    {"code": "DIS", "name": "迪士尼", "basePrice": 95, "volatility": 0.028, "drift": 0.0001},
    {"code": "MCD", "name": "麦当劳", "basePrice": 285, "volatility": 0.018, "drift": 0.00012},
    {"code": "NKE", "name": "耐克", "basePrice": 98, "volatility": 0.026, "drift": 0.0001},
    {"code": "PEP", "name": "百事可乐", "basePrice": 172, "volatility": 0.016, "drift": 0.0001},
    {"code": "COST", "name": "好市多", "basePrice": 725, "volatility": 0.02, "drift": 0.00018},
    {"code": "GOOGL", "name": "谷歌", "basePrice": 142, "volatility": 0.03, "drift": 0.00015},
    {"code": "AMZN", "name": "亚马逊", "basePrice": 155, "volatility": 0.035, "drift": 0.0001},
    {"code": "NVDA", "name": "英伟达", "basePrice": 495, "volatility": 0.045, "drift": 0.0003},
    {"code": "META", "name": "Meta", "basePrice": 358, "volatility": 0.04, "drift": 0.0002},
    {"code": "TSLA", "name": "特斯拉", "basePrice": 248, "volatility": 0.05, "drift": 0.00005},
    {"code": "NFLX", "name": "奈飞", "basePrice": 480, "volatility": 0.042, "drift": 0.00018},
    {"code": "AMD", "name": "AMD", "basePrice": 128, "volatility": 0.048, "drift": 0.00025},
    {"code": "INTC", "name": "英特尔", "basePrice": 43, "volatility": 0.032, "drift": 0.00005},
    {"code": "CRM", "name": "Salesforce", "basePrice": 275, "volatility": 0.035, "drift": 0.00015},
    {"code": "ORCL", "name": "甲骨文", "basePrice": 125, "volatility": 0.028, "drift": 0.00012},
    {"code": "BA", "name": "波音", "basePrice": 215, "volatility": 0.038, "drift": 0.0001},
    {"code": "GE", "name": "通用电气", "basePrice": 158, "volatility": 0.035, "drift": 0.00012},
    {"code": "CAT", "name": "卡特彼勒", "basePrice": 335, "volatility": 0.03, "drift": 0.00015},
    {"code": "PYPL", "name": "PayPal", "basePrice": 62, "volatility": 0.04, "drift": 0.00008},
    {"code": "SQ", "name": "Block", "basePrice": 72, "volatility": 0.052, "drift": 0.0001},
    {"code": "SNAP", "name": "Snap", "basePrice": 11, "volatility": 0.06, "drift": 0.00005},
    {"code": "UBER", "name": "优步", "basePrice": 68, "volatility": 0.045, "drift": 0.0001},
    {"code": "SPOT", "name": "Spotify", "basePrice": 245, "volatility": 0.05, "drift": 0.00012},
    {"code": "COIN", "name": "Coinbase", "basePrice": 155, "volatility": 0.065, "drift": 0.00008},
    {"code": "F", "name": "福特", "basePrice": 12, "volatility": 0.04, "drift": 0.00005},
    {"code": "GM", "name": "通用汽车", "basePrice": 38, "volatility": 0.035, "drift": 0.00006},
    {"code": "PFE", "name": "辉瑞", "basePrice": 28, "volatility": 0.03, "drift": 0.00004},
    {"code": "SNE", "name": "索尼", "basePrice": 88, "volatility": 0.032, "drift": 0.00012},
    {"code": "RIVN", "name": "Rivian", "basePrice": 12, "volatility": 0.07, "drift": 0.00008},
    {"code": "LCID", "name": "Lucid", "basePrice": 3.2, "volatility": 0.068, "drift": 0.00002},
    {"code": "PLTR", "name": "Palantir", "basePrice": 22, "volatility": 0.055, "drift": 0.0001},
    {"code": "SOFI", "name": "SoFi", "basePrice": 8.5, "volatility": 0.058, "drift": 0.00004},
    {"code": "NOK", "name": "诺基亚", "basePrice": 3.8, "volatility": 0.055, "drift": 0.00002},
    {"code": "SIRI", "name": "SiriusXM", "basePrice": 4.2, "volatility": 0.045, "drift": 0.00003},
    {"code": "BB", "name": "黑莓", "basePrice": 2.8, "volatility": 0.065, "drift": 0.00001},
    {"code": "SAVE", "name": "Spirit航空", "basePrice": 8.5, "volatility": 0.058, "drift": 0.00004},
    {"code": "T", "name": "AT&T", "basePrice": 17, "volatility": 0.025, "drift": 0.00005},
    {"code": "VZ", "name": "威瑞森", "basePrice": 40, "volatility": 0.022, "drift": 0.00006},
]

def normal_random():
    """Box-Muller 正态分布"""
    u, v = 0.0, 0.0
    while u == 0: u = random.random()
    while v == 0: v = random.random()
    return math.sqrt(-2.0 * math.log(u)) * math.cos(2.0 * math.pi * v)

class Room:
    def __init__(self, rid, host):
        self.room_id, self.host = rid, host
        self.players: Dict = {}
        self.angry: Set = set()
        self.blackwood: Set = set()
        # 股票价格引擎
        self.game_time = datetime(2024, 1, 15, 9, 30)
        self.stocks = {}
        self.price_task = None
        for s in STOCK_DEFS:
            price = s["basePrice"] * (0.95 + random.random() * 0.1)
            self.stocks[s["code"]] = {
                "code": s["code"], "name": s["name"],
                "basePrice": s["basePrice"], "volatility": s["volatility"],
                "drift": s["drift"], "price": price,
                "openPrice": price, "change": 0.0
            }

    async def start_price_loop(self):
        """每秒更新价格并广播"""
        while self.players:
            self._tick_prices()
            self.broadcast_prices()
            await asyncio.sleep(1)

    def _tick_prices(self):
        """推进1分钟，更新所有股价"""
        self.game_time += timedelta(minutes=1)
        h, m = self.game_time.hour, self.game_time.minute
        # 跳过非交易时间
        if h >= 16:
            # 跳到下个交易日开盘
            self.game_time += timedelta(days=1)
            self.game_time = self.game_time.replace(hour=9, minute=30, second=0, microsecond=0)
            while self.game_time.weekday() >= 5:
                self.game_time += timedelta(days=1)
            for s in self.stocks.values():
                s["openPrice"] = s["price"]
                s["change"] = 0.0
        elif h < 9 or (h == 9 and m < 30):
            self.game_time = self.game_time.replace(hour=9, minute=30, second=0, microsecond=0)

        h, m = self.game_time.hour, self.game_time.minute
        is_open = 9 <= h < 16 and not (h == 9 and m < 30)
        dt = 1.0 / (6.5 * 60)
        if not is_open:
            dt *= 0.1

        for s in self.stocks.values():
            z = normal_random() * (0.3 if not is_open else 1.0)
            s["price"] *= math.exp((s["drift"] - s["volatility"]**2 / 2) * dt + s["volatility"] * math.sqrt(dt) * z)

        # 黑木持续下跌：被标记玩家的持仓股票每tick额外下跌0.5%
        if self.blackwood:
            affected_codes = set()
            for target in self.blackwood:
                if target in self.players:
                    for code, h in self.players[target].get("holdings", {}).items():
                        if h.get("shares", 0) > 0 and code in self.stocks:
                            affected_codes.add(code)
            for code in affected_codes:
                self.stocks[code]["price"] *= 0.995

        for s in self.stocks.values():
            s["change"] = ((s["price"] - s["openPrice"]) / s["openPrice"]) * 100

    def broadcast_prices(self):
        """广播当前所有股价"""
        prices = {code: {"price": s["price"], "change": s["change"]} for code, s in self.stocks.items()}
        self.broadcast({
            "type": "price_update",
            "prices": prices,
            "gameTime": self.game_time.isoformat()
        })

    def add_player(self, name, ws, funds, holdings):
        if name in self.players:
            name = f"{name}_{random.randint(100,999)}"
        self.players[name] = {"ws": ws, "funds": funds, "holdings": holdings, "total_assets": funds}
        return name

    def remove_player(self, name):
        self.players.pop(name, None)
        self.angry.discard(name)
        self.blackwood.discard(name)

    def broadcast(self, msg, exclude=None):
        for n, p in list(self.players.items()):
            if n != exclude:
                try: asyncio.create_task(p["ws"].send(json.dumps(msg)))
                except: pass

    def get_leaderboard(self):
        """获取排行榜数据"""
        rankings = []
        for name, p in self.players.items():
            total = p.get("total_assets", p["funds"])
            rankings.append({"name": name, "funds": p["funds"], "total_assets": total})
        rankings.sort(key=lambda x: x["total_assets"], reverse=True)
        return rankings

    def broadcast_leaderboard(self):
        """广播排行榜"""
        board = self.get_leaderboard()
        self.broadcast({"type": "leaderboard", "rankings": board})

class Server:
    def __init__(self):
        self.rooms: Dict[str, Room] = {}
        self.ip = get_local_ip()

    async def handle(self, ws, path):
        room, name = None, None
        try:
            async for msg in ws:
                d = json.loads(msg)
                t = d.get("type")

                if t == "join":
                    name = d.get("playerName", "玩家")
                    rid = d.get("roomId", str(WS_PORT))
                    funds = d.get("funds", 100000)
                    holdings = d.get("holdings", {})

                    is_new_room = rid not in self.rooms
                    if is_new_room:
                        self.rooms[rid] = Room(rid, name)
                    room = self.rooms[rid]
                    name = room.add_player(name, ws, funds, holdings)
                    is_host = room.host == name

                    # 启动价格循环
                    if is_new_room:
                        task = asyncio.create_task(room.start_price_loop())
                        room.price_task = task

                    # 发送欢迎消息（含初始股价）
                    stock_data = {}
                    for code, s in room.stocks.items():
                        stock_data[code] = {"price": s["price"], "change": s["change"]}
                    await ws.send(json.dumps({
                        "type": "welcome",
                        "roomId": rid,
                        "isHost": is_host,
                        "players": [{"name": n} for n in room.players],
                        "serverIp": self.ip,
                        "fullAddress": f"http://{self.ip}:{HTTP_PORT}/room/{rid}",
                        "rankings": room.get_leaderboard(),
                        "stocks": stock_data,
                        "gameTime": room.game_time.isoformat()
                    }))
                    room.broadcast({"type": "player_joined", "playerName": name, "players": [{"name": n} for n in room.players]}, exclude=name)
                    room.broadcast_leaderboard()

                elif t == "chat" and room and name:
                    room.broadcast({"type": "chat", "sender": name, "text": d.get("text", "")})

                elif t == "blackwood" and room and name:
                    if name != room.host:
                        await ws.send(json.dumps({"type": "chat", "sender": "系统", "text": "权限不足，仅房主可执行此操作"}))
                        continue
                    target = d.get("target", "")
                    if not target or target not in room.players:
                        await ws.send(json.dumps({"type": "chat", "sender": "系统", "text": f"玩家 {target} 不存在或已离开"}))
                        continue
                    if target in room.blackwood:
                        room.blackwood.discard(target)
                        room.broadcast_prices()
                        room.broadcast_leaderboard()
                        await ws.send(json.dumps({"type": "chat", "sender": "系统", "text": f"{target} 已解除持续下跌"}))
                    else:
                        target_holdings = room.players[target].get("holdings", {})
                        affected = []
                        for code, h in target_holdings.items():
                            if h.get("shares", 0) > 0 and code in room.stocks:
                                affected.append(f"{room.stocks[code]['name']}({code})")
                        if not affected:
                            await ws.send(json.dumps({"type": "chat", "sender": "系统", "text": f"{target} 没有任何持仓股票"}))
                            continue
                        room.blackwood.add(target)
                        room.broadcast_prices()
                        room.broadcast_leaderboard()
                        room.broadcast({"type": "chat", "sender": "系统", "text": f"☠️ {target} 的持仓股票 {', '.join(affected)} 将持续下跌！"})

                elif t == "give_money" and room and name:
                    r = d.get("receiver", "")
                    amt = d.get("amount", 0)
                    s, rcv = room.players.get(name), room.players.get(r)
                    if s and rcv and s["funds"] >= amt:
                        s["funds"] -= amt; rcv["funds"] += amt
                        s["total_assets"] = s.get("total_assets", 0) - amt
                        rcv["total_assets"] = rcv.get("total_assets", 0) + amt
                        await s["ws"].send(json.dumps({"type": "give_money", "success": True, "message": f"向 {r} 转账 ${amt}", "funds": s["funds"]}))
                        await rcv["ws"].send(json.dumps({"type": "give_money", "success": True, "message": f"收到 {name} 赠送的 ${amt}", "funds": rcv["funds"]}))
                        room.broadcast_leaderboard()

                elif t == "give_stock" and room and name:
                    r, code, shares = d.get("receiver", ""), d.get("stockCode", "").upper(), d.get("shares", 1)
                    s, rcv = room.players.get(name), room.players.get(r)
                    if s and rcv and s["holdings"].get(code, {}).get("shares", 0) >= shares:
                        s["holdings"][code]["shares"] -= shares
                        if code not in rcv["holdings"]: rcv["holdings"][code] = {"shares": 0}
                        rcv["holdings"][code]["shares"] += shares
                        for n, p in [(name, s), (r, rcv)]:
                            await p["ws"].send(json.dumps({"type": "give_stock", "success": True, "message": f"{'给' if n==name else '收到'} {r if n==name else name} {shares} 股 {code}", "holdings": p["holdings"], "funds": p["funds"]}))

                elif t == "angry" and room and name:
                    if name not in room.angry:
                        room.angry.add(name)
                        room.players[name]["funds"] += 200
                        room.players[name]["total_assets"] = room.players[name].get("total_assets", 0) + 200
                        await ws.send(json.dumps({"type": "angry", "success": True, "message": "愤怒! 获得 $200", "funds": room.players[name]["funds"]}))
                        room.broadcast_leaderboard()

                elif t == "speed_hour" and room and name:
                    # 加速1小时（房主可用）
                    for _ in range(60):
                        room._tick_prices()
                    room.broadcast_prices()
                    room.broadcast_leaderboard()

                elif t == "skip_close" and room and name:
                    # 跳到收盘（房主可用）
                    while not (room.game_time.hour == 16 and room.game_time.minute == 0):
                        room._tick_prices()
                    room.broadcast_prices()
                    room.broadcast_leaderboard()

                elif t == "update_state" and room and name:
                    if name in room.players:
                        room.players[name]["funds"] = d.get("funds", room.players[name]["funds"])
                        room.players[name]["total_assets"] = d.get("total_assets", d.get("funds", 0))
                        room.players[name]["holdings"] = d.get("holdings", room.players[name]["holdings"])
                    room.broadcast_leaderboard()

                elif t == "leave" and room and name:
                    self._leave(room, name)
                    room, name = None, None
        except: pass
        finally:
            if room and name: self._leave(room, name)

    def _leave(self, room, name):
        room.remove_player(name)
        room.broadcast({"type": "player_left", "playerName": name, "players": [{"name": n} for n in room.players]})
        if not room.players:
            if room.price_task:
                room.price_task.cancel()
            self.rooms.pop(room.room_id, None)
        elif room.host == name and room.players:
            room.host = list(room.players.keys())[0]
            room.broadcast({"type": "system", "message": f"新房主: {room.host}"})
        if room.players:
            room.broadcast_leaderboard()

def flask_run():
    app.run(host=HOST, port=HTTP_PORT, debug=False, use_reloader=False)

async def main():
    server = Server()
    app_config['local_ip'] = server.ip

    print("=" * 50)
    print("  股票游戏联机服务器")
    print("=" * 50)
    print(f"\n本机IP: {server.ip}")
    print(f"\n朋友加入方式:")
    print(f"  打开浏览器访问: http://{server.ip}:{HTTP_PORT}/room/8765")
    print("\n按 Ctrl+C 停止\n")

    threading.Thread(target=flask_run, daemon=True).start()
    print(f"[HTTP] http://{server.ip}:{HTTP_PORT}")
    print(f"[WS]   ws://{server.ip}:{WS_PORT}")

    async with ws_serve(server.handle, HOST, WS_PORT):
        await asyncio.Future()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n服务器已关闭")
