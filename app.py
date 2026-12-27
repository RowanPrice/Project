import time
from flask import Flask, jsonify, redirect, render_template, request, send_from_directory, url_for
from controller import Game
import os

app = Flask(__name__)
game = Game()
last_update = time.monotonic()
game_mode = "map"

def update_game():
    global last_update
    now = time.monotonic()
    elapsed = now - last_update
    last_update = now
    game.update_enrichment(elapsed)
    game.update_energy()
    game.update_battery(elapsed)
    if game.battery.mode != "charging":
        game.update_money(elapsed)
        game.update_current_contract(elapsed)
    else:
        game.update_money(elapsed,0)
        game.update_current_contract(elapsed,0)
    if game.power_plant_on:
        game.update_temperature()
        game.update_fuel(elapsed)
    elif not game.scrammed_recently:
        game.scram()

def state():
    center = game.get_center_status()
    enrichment = game.get_enrichment_status()
    reactor = game.get_status()
    return {
        "money": game.money,
        "mode": game_mode,
        "power_plant_on": game.power_plant_on,
        "reactor": reactor,
        "battery": {
            "charge": game.battery.current_charge,
            "capacity": game.battery.capacity,
            "max_charge_rate": game.battery.max_charge_rate,
            "max_discharge_rate": game.battery.max_discharge_rate,
            "mode": game.battery.mode,
            "rate_percentage": game.battery.rate_percentage
        },
        "science": {
            "enriched_fuel": center["enriched_fuel"],
            "unenriched_fuel": center["unenriched_fuel"],
            "enrichment": enrichment,
            "upgrades": center["upgrades"]
        },
        "administration": {
            "active_contract": game.active_contract,
            "contracts": [
                {"index": contract_index, **game.contracts[contract_index]}
                for contract_index in game.displayed_contract_indices
            ]
        }
    }

@app.route("/")
def index():
    update_game()
    return render_template("index.html", data=state())

@app.route("/battery-image/<filename>")
def battery_image(filename):
    if filename not in ("Battery_no_zap.svg", "Battery_zap.svg"):
        return "Not found", 404
    return send_from_directory(os.path.join(app.root_path, "sprites", "interior_sprites"), filename)

@app.route("/map-image/<filename>")
def map_image(filename):
    if filename not in ("Power_plant.svg", "Power_plant2.svg", "Science-centre.svg", "Battery_map.svg", "Administrative_building.svg", "Map_background.svg"):
        return "Not found", 404
    return send_from_directory(os.path.join(app.root_path, "sprites", "map_sprites"), filename)

@app.route("/centrifuge-image/<filename>")
def centrifuge_image(filename):
    if filename not in ("Centrifuge_closed.svg", "Centrifuge_open.svg"):
        return "Not found", 404
    return send_from_directory(os.path.join(app.root_path, "sprites", "interior_sprites"), filename)

@app.post("/building/<building>")
def enter_building(building):
    global game_mode
    if building in ("power_plant", "science_center", "battery", "administration"):
        game_mode = building
    return redirect(url_for("index"))

@app.post("/map")
def return_to_map():
    global game_mode
    game_mode = "map"
    return redirect(url_for("index"))

@app.post("/dev/add-money")
def add_dev_money():
    game.money = game.money*10
    return jsonify(state())

@app.post("/administration/start-contract")
def start_contract():
    contract_index = int(request.form.get("contract", -1))
    if 0 <= contract_index < len(game.contracts):
        game.active_contract = contract_index
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        update_game()
        return jsonify(state())
    return redirect(url_for("index"))

@app.post("/battery/<action>")
def battery_action(action):
    if action in ("charging", "discharging"):
        game.select_battery_mode(action)
    elif action == "stop":
        game.battery.mode = None
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        update_game()
        return jsonify(state())
    return redirect(url_for("index"))

@app.route("/state")
def get_state():
    update_game()
    return jsonify(state())

@app.post("/mode/<mode>")
def set_mode(mode):
    global game_mode
    if mode in ("power_plant", "science_center", "battery","administration"):
        game_mode = mode
    return redirect(url_for("index"))

@app.post("/reactor/<action>")
def reactor_action(action):
    rod_values = request.form.getlist("rods")
    if not rod_values:
        rod_values = [request.form.get("rod", game.reactor.current_rod)]
    rod_indices = [int(value) for value in rod_values]
    if action == "select":
        if 0 <= rod_indices[0] < game.reactor.num_rods:
            game.reactor.current_rod = rod_indices[0]
    elif action == "raise":
        for rod_index in rod_indices:
            game.raise_rod(rod_index, 5)
    elif action == "lower":
        for rod_index in rod_indices:
            game.lower_rod(rod_index, 5)
    elif action == "scram":
        game.scram()
    elif action == "toggle_power_plant":
        game.change_power_plant_state()
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        update_game()
        return jsonify(state())
    return redirect(url_for("index"))

@app.post("/science/buy-fuel")
def buy_fuel():
    amount = int(request.form.get("amount", 0))
    purchased = game.buy_unenriched_fuel(amount)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        update_game()
        response = state()
        response["action_succeeded"] = purchased
        return jsonify(response)
    return redirect(url_for("index"))

@app.post("/science/start-enrichment")
def start_enrichment():
    amount = int(request.form.get("amount", 0))
    started = game.start_enrichment(amount)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        update_game()
        response = state()
        response["action_succeeded"] = started
        return jsonify(response)
    return redirect(url_for("index"))

@app.post("/science/skip-enrichment")
def skip_enrichment():
    skipped = game.skip_enrichment()
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        update_game()
        response = state()
        response["action_succeeded"] = skipped
        return jsonify(response)
    return redirect(url_for("index"))

@app.post("/science/purchase-upgrade")
def purchase_upgrade():
    purchased = game.purchase_upgrade(
        request.form.get("category", ""),
        request.form.get("name", "")
    )
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        update_game()
        response = state()
        response["purchase_succeeded"] = purchased
        return jsonify(response)
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(debug=True)
