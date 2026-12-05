import flask
import pymysql
import os

from dotenv import load_dotenv

from db import get_connection

load_dotenv()

app = flask.Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")


@app.route("/")
def index():
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute("""SELECT
            (SELECT COUNT(*) FROM customers) AS customers,
            (SELECT COUNT(*) FROM shipments) AS shipments,
            (SELECT COUNT(*) FROM facilities) AS facilities,
            (SELECT COUNT(*) FROM trips WHERE arrival_date IS NULL) AS trips_on_road,
            (SELECT COUNT(*) FROM trips WHERE arrival_date IS NOT NULL) AS trips_done,
            (SELECT COUNT(*) FROM claims
             WHERE status IN ('new', 'pending')) AS open_claims""")
        stats = cursor.fetchone()
    connection.close()
    return flask.render_template("index.html", stats=stats)


@app.route("/facilities")
def list_facilities():
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute("""SELECT f.facility_id, f.name, f.facility_type,
         f.street, f.postal_code, f.city, h.name AS hub_name
         FROM facilities f
         LEFT JOIN facilities h ON f.hub_id = h.facility_id""")
        data = cursor.fetchall()
    connection.close()
    return flask.render_template("facilities.html", facilities=data)


@app.route("/customers")
def list_customers():
    q = flask.request.args.get("q")
    params = []
    sql = """SELECT customer_id, customer_type, name,
        nip, email, phone, city FROM customers"""
    if q:
        sql += " WHERE name LIKE %s OR email LIKE %s"
        params.append("%" + q + "%")
        params.append("%" + q + "%")
    sql += " ORDER BY name"
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        data = cursor.fetchall()
    connection.close()
    return flask.render_template("customers.html", customers=data, q=q)


def get_customer_form_data():
    form = flask.request.form
    return (
        form.get("name"),
        form.get("customer_type"),
        form.get("email"),
        form.get("phone"),
        form.get("nip").strip() or None,
        form.get("street"),
        form.get("city"),
        form.get("postal_code"),
    )


def modify_row(sql, params, success_message, error_messages):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
        connection.commit()
        flask.flash(success_message, "success")
    except pymysql.MySQLError as e:
        flask.flash(error_messages.get(e.args[0], "Operation failed"), "error")
    finally:
        connection.close()


@app.route("/customers/new", methods=["GET", "POST"])
def add_customer():
    if flask.request.method == "POST":
        modify_row(
            """INSERT INTO customers (name, customer_type, email,
            phone, nip, street, city, postal_code)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            get_customer_form_data(),
            "Customer successfully added",
            {
                1062: "A customer with this email or NIP already exists",
                3819: "Persons can't have a NIP, companies must have one",
            },
        )
        return flask.redirect(flask.url_for("list_customers"))
    return flask.render_template("customer_form.html")


@app.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
def edit_customer(customer_id):
    if flask.request.method == "POST":
        modify_row(
            """UPDATE customers SET name = %s, customer_type = %s, email = %s,
            phone = %s, nip = %s, street = %s, city = %s, postal_code = %s
            WHERE customer_id = %s""",
            get_customer_form_data() + (customer_id,),
            "Customer successfully updated",
            {
                1062: "A customer with this email or NIP already exists",
                3819: "Persons can't have a NIP, companies must have one",
            },
        )
        return flask.redirect(flask.url_for("list_customers"))

    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
        customer = cursor.fetchone()
    connection.close()
    if customer is None:
        flask.abort(404)
    return flask.render_template("customer_form.html", customer=customer)


@app.route("/customers/<int:customer_id>/delete", methods=["POST"])
def delete_customer(customer_id):
    modify_row(
        "DELETE FROM customers WHERE customer_id = %s",
        (customer_id,),
        "Customer successfully deleted",
        {1451: "Can't delete: this customer has shipments"},
    )
    return flask.redirect(flask.url_for("list_customers"))


@app.route("/shipments")
def list_shipments():
    sort_columns = {
        "date": "s.shipping_date",
        "weight": "s.weight_kg",
        "price": "s.price",
    }
    origin = flask.request.args.get("origin")
    sender = flask.request.args.get("sender")
    sql = """SELECT s.shipment_id, s.tracking_number,
        s.shipping_date, s.receiver_first_name, s.receiver_last_name,
        s.weight_kg, s.price, s.cod,c.name AS sender_name,
        o.name AS origin_name, d.name AS destination_name FROM shipments s
        JOIN customers c ON s.sender_id = c.customer_id
        JOIN facilities o ON s.origin_facility_id = o.facility_id
        JOIN facilities d ON s.destination_facility_id = d.facility_id"""
    conditions, params = [], []
    if origin:
        conditions.append("s.origin_facility_id = %s")
        params.append(origin)
    if sender:
        conditions.append("s.sender_id = %s")
        params.append(sender)
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sort = flask.request.args.get("sort")
    direction = flask.request.args.get("dir")
    column = sort_columns.get(sort, "s.shipping_date")
    if direction == "asc":
        direction = "ASC"
    else:
        direction = "DESC"
    sql += f" ORDER BY {column} {direction}, s.shipment_id"
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        shipments = cursor.fetchall()
    connection.close()
    customers, facilities = get_form_choices()
    return flask.render_template(
        "shipments.html",
        shipments=shipments,
        customers=customers,
        facilities=facilities,
    )


def get_shipment_form_data():
    form = flask.request.form
    return (
        form.get("receiver_first_name"),
        form.get("receiver_last_name"),
        form.get("receiver_phone_number").strip() or None,
        form.get("receiver_street"),
        form.get("receiver_postal_code"),
        form.get("receiver_city"),
        form.get("sender_id"),
        form.get("destination_facility_id"),
        form.get("origin_facility_id"),
        form.get("weight_kg"),
        form.get("cod").strip() or None,
    )


def get_form_choices():
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute("SELECT customer_id, name FROM customers ORDER BY name")
        customers = cursor.fetchall()
        cursor.execute("SELECT facility_id, name FROM facilities ORDER BY name")
        facilities = cursor.fetchall()
    connection.close()
    return customers, facilities


def flash_shipment_error(e, action):
    if "employee_id" in e.args[1]:
        flask.flash("No courier at the origin facility, shipment not created", "error")
    elif e.args[0] in (1048, 3819):
        flask.flash("Weight must be between 0.1 and 100 kg", "error")
    else:
        flask.flash(f"Could not {action} shipment", "error")


@app.route("/shipments/new", methods=["GET", "POST"])
def add_shipment():
    if flask.request.method == "POST":
        data = get_shipment_form_data()
        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute("""SELECT MAX(tracking_number)
                AS last_tracking FROM shipments""")
                row = cursor.fetchone()
                new_tracking_number = str(int(row["last_tracking"]) + 1)
                cursor.execute(
                    """INSERT INTO shipments (receiver_first_name,
                                receiver_last_name, receiver_phone_number,
                                receiver_street, receiver_postal_code, receiver_city,
                                sender_id, destination_facility_id, origin_facility_id,
                                weight_kg, cod, tracking_number, price)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                (SELECT price FROM weight_tariffs WHERE %s BETWEEN
                                weight_from AND weight_to))""",
                    data + (new_tracking_number, data[9]),
                )
                new_id = cursor.lastrowid
                cursor.execute(
                    """
                    INSERT INTO scan_events (shipment_id, event_type_id,
                     employee_id, facility_id, scan_date)
                    VALUES (%s, 1, (SELECT employee_id FROM employees WHERE facility_id
                    = %s AND role = 'courier' LIMIT 1), NULL, NOW())
                    """,
                    (new_id, data[8]),
                )
                connection.commit()
                flask.flash(
                    f"Shipment {new_tracking_number} successfully added", "success"
                )
        except (pymysql.err.IntegrityError, pymysql.err.OperationalError) as e:
            connection.rollback()
            flash_shipment_error(e, "add")
        finally:
            connection.close()
        return flask.redirect(flask.url_for("list_shipments"))
    customers, facilities = get_form_choices()
    return flask.render_template(
        "shipment_form.html", customers=customers, facilities=facilities
    )


@app.route("/shipments/<int:shipment_id>/edit", methods=["GET", "POST"])
def edit_shipment(shipment_id):
    if flask.request.method == "POST":
        connection = get_connection()
        data = get_shipment_form_data()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """UPDATE shipments SET receiver_first_name = %s,
                receiver_last_name = %s, receiver_phone_number = %s,
                receiver_street = %s, receiver_postal_code = %s,
                receiver_city = %s, sender_id = %s, destination_facility_id = %s,
                origin_facility_id = %s, weight_kg = %s, cod = %s,
                price = (SELECT price FROM weight_tariffs WHERE %s
                BETWEEN weight_from AND weight_to)
                WHERE shipment_id = %s""",
                    data + (data[9], shipment_id),
                )
                connection.commit()
                flask.flash("Shipment successfully updated", "success")
        except (pymysql.err.IntegrityError, pymysql.err.OperationalError) as e:
            flash_shipment_error(e, "edit")
        finally:
            connection.close()
        return flask.redirect(flask.url_for("list_shipments"))
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM shipments WHERE shipment_id = %s", (shipment_id,))
        shipment = cursor.fetchone()
    connection.close()
    if shipment is None:
        flask.abort(404)
    customers, facilities = get_form_choices()
    return flask.render_template(
        "shipment_form.html",
        customers=customers,
        facilities=facilities,
        shipment=shipment,
    )


@app.route("/shipments/<int:shipment_id>/delete", methods=["POST"])
def delete_shipment(shipment_id):
    modify_row(
        "DELETE FROM shipments WHERE shipment_id = %s",
        (shipment_id,),
        "Shipment successfully deleted",
        {1451: "Can't delete: shipment has scans, trips or claims."},
    )
    return flask.redirect(flask.url_for("list_shipments"))


@app.route("/trips")
def list_trips():
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute("""SELECT t.trip_id, t.departure_date,
        t.arrival_date, v.plate_number,
        CONCAT(e.first_name, ' ', e.last_name) AS driver_name,
        o.name AS origin_name, d.name AS destination_name
        FROM trips t JOIN vehicles v ON t.vehicle_id = v.vehicle_id
        JOIN employees e ON t.driver_id = e.employee_id
        JOIN facilities d ON t.destination_facility_id = d.facility_id
        JOIN facilities o ON t.origin_facility_id = o.facility_id
        ORDER BY t.departure_date DESC""")
        trips = cursor.fetchall()
    connection.close()
    return flask.render_template("trips.html", trips=trips)


@app.route("/trips/<int:trip_id>")
def trip_details(trip_id):
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT t.trip_id, t.departure_date,
            t.arrival_date, v.plate_number,
            CONCAT(e.first_name, ' ', e.last_name) AS driver_name,
            o.name AS origin_name, d.name AS destination_name,
            v.capacity_kg
            FROM trips t JOIN vehicles v ON t.vehicle_id = v.vehicle_id
            JOIN employees e ON t.driver_id = e.employee_id
            JOIN facilities d ON t.destination_facility_id = d.facility_id
            JOIN facilities o ON t.origin_facility_id = o.facility_id
            WHERE t.trip_id = %s""",
            (trip_id,),
        )
        trip = cursor.fetchone()
        cursor.execute(
            """SELECT s.shipment_id, s.tracking_number,
            s.receiver_first_name, s.receiver_last_name,
            s.receiver_city, s.weight_kg FROM trip_shipments ts
            JOIN shipments s ON s.shipment_id = ts.shipment_id
            WHERE ts.trip_id = %s""",
            (trip_id,),
        )
        shipments = cursor.fetchall()
        cursor.execute(
            """SELECT shipment_id, tracking_number
            FROM shipments
            WHERE shipment_id NOT IN (
                SELECT shipment_id FROM trip_shipments WHERE trip_id = %s
            ) ORDER BY shipment_id""",
            (trip_id,),
        )
        available = cursor.fetchall()
    connection.close()
    if trip is None:
        flask.abort(404)
    return flask.render_template(
        "trip_details.html", trip=trip, shipments=shipments, available=available
    )


@app.route("/trips/<int:trip_id>/shipments/add", methods=["POST"])
def add_trip_shipment(trip_id):
    shipment_id = flask.request.form.get("shipment_id")
    modify_row(
        "INSERT INTO trip_shipments (trip_id, shipment_id) VALUES (%s, %s)",
        (trip_id, shipment_id),
        "Shipment successfully added",
        {1062: "This shipment is already on this trip"},
    )
    return flask.redirect(flask.url_for("trip_details", trip_id=trip_id))


@app.route("/trips/<int:trip_id>/shipments/<int:shipment_id>/remove", methods=["POST"])
def remove_trip_shipment(trip_id, shipment_id):
    modify_row(
        "DELETE FROM trip_shipments WHERE trip_id = %s AND shipment_id = %s",
        (trip_id, shipment_id),
        "Shipment successfully removed",
        {},
    )
    return flask.redirect(flask.url_for("trip_details", trip_id=trip_id))


@app.route("/vehicles")
def list_vehicles():
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute("""SELECT v.vehicle_id, v.plate_number, v.vehicle_type,
        v.model, v.capacity_kg, f.name AS base_name FROM vehicles v
        JOIN facilities f ON v.base_facility_id = f.facility_id
        ORDER BY v.vehicle_id DESC""")
        vehicles = cursor.fetchall()
    connection.close()
    return flask.render_template("vehicles.html", vehicles=vehicles)


def get_vehicle_form_data():
    form = flask.request.form
    return (
        form.get("plate_number"),
        form.get("vehicle_type"),
        form.get("model"),
        form.get("capacity_kg"),
        form.get("base_facility_id"),
    )


@app.route("/vehicles/new", methods=["GET", "POST"])
def add_vehicle():
    if flask.request.method == "POST":
        data = get_vehicle_form_data()
        modify_row(
            """INSERT INTO vehicles (plate_number, vehicle_type,
        model, capacity_kg, base_facility_id)
        VALUES (%s, %s, %s, %s, %s)""",
            data,
            "Vehicle successfully added",
            {
                1062: "Plate number already exists",
                3819: "Capacity must be greater than 0",
            },
        )
        return flask.redirect(flask.url_for("list_vehicles"))
    _, facilities = get_form_choices()
    return flask.render_template("vehicle_form.html", facilities=facilities)


@app.route("/vehicles/<int:vehicle_id>/edit", methods=["GET", "POST"])
def edit_vehicle(vehicle_id):
    if flask.request.method == "POST":
        modify_row(
            """UPDATE vehicles SET plate_number = %s, vehicle_type = %s,
         model = %s, capacity_kg = %s, base_facility_id = %s WHERE vehicle_id = %s""",
            get_vehicle_form_data() + (vehicle_id,),
            "Vehicle successfully updated",
            {
                1062: "Plate number already exists",
                3819: "Capacity must be greater than 0",
            },
        )
        return flask.redirect(flask.url_for("list_vehicles"))
    connection = get_connection()
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT * FROM vehicles WHERE vehicle_id = %s""", (vehicle_id,)
        )
        vehicle = cursor.fetchone()
    connection.close()
    if vehicle is None:
        flask.abort(404)
    _, facilities = get_form_choices()
    return flask.render_template(
        "vehicle_form.html", vehicle=vehicle, facilities=facilities
    )


@app.route("/vehicles/<int:vehicle_id>/delete", methods=["POST"])
def delete_vehicle(vehicle_id):
    modify_row(
        """DELETE FROM vehicles WHERE vehicle_id = %s""",
        (vehicle_id,),
        "Vehicle successfully deleted",
        {1451: "Can't delete: this vehicle has trips"},
    )
    return flask.redirect(flask.url_for("list_vehicles"))


@app.route("/reports")
def list_reports():
    return flask.render_template("reports.html")


@app.route("/reports/r3")
def report_r3():
    date_from = flask.request.args.get("date_from")
    date_to = flask.request.args.get("date_to")
    if not date_from:
        date_from = "2026-11-01"
    if not date_to:
        date_to = "2026-11-30"
    if date_from > date_to:
        date_from, date_to = date_to, date_from
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT c.customer_id, c.name, c.email,
                            c.customer_type FROM customers c
                            LEFT JOIN shipments s
                            ON s.sender_id = c.customer_id
                            AND s.shipping_date BETWEEN %s AND %s
                            WHERE s.shipment_id IS NULL ORDER BY c.name""",
                (date_from, date_to),
            )
            report = cursor.fetchall()
            cursor.execute("""SELECT f.facility_id, f.name, f.facility_type, f.city
                            FROM facilities f WHERE NOT EXISTS (
                                SELECT 1 FROM employees e WHERE
                                e.facility_id = f.facility_id)
                            """)
            empty_facilities = cursor.fetchall()
    finally:
        connection.close()
    return flask.render_template(
        "report_r3.html",
        report=report,
        date_from=date_from,
        date_to=date_to,
        empty_facilities=empty_facilities,
    )


@app.route("/reports/r1")
def report_r1():
    min_count = flask.request.args.get("min_count", 1, type=int)
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT c.customer_id, c.name, c.email,
                o.name AS origin_name,
                COUNT(s.shipment_id) AS shipment_count,
                SUM(s.price) AS total_price,
                ROUND(AVG(s.weight_kg), 2) AS avg_weight,
                DATE(MIN(s.shipping_date)) AS first_shipment
                FROM shipments s
                JOIN facilities o ON s.origin_facility_id = o.facility_id
                JOIN customers c ON s.sender_id = c.customer_id
                GROUP BY c.customer_id, c.name, c.email, o.name
                HAVING (shipment_count >= %s)
                ORDER BY shipment_count DESC, total_price DESC""",
                (min_count,),
            )
            report = cursor.fetchall()
    finally:
        connection.close()
    return flask.render_template(
        "report_r1.html",
        report=report,
        min_count=min_count,
    )


@app.route("/reports/r2")
def report_r2():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""SELECT c.customer_id, c.name, SUM(s.price)
                AS total_spent FROM shipments s
                JOIN customers c ON s.sender_id = c.customer_id
                GROUP BY c.customer_id, c.name
                HAVING total_spent > (
                    SELECT AVG(total_price)
                    FROM (
                        SELECT sender_id, SUM(price) AS total_price FROM shipments
                        GROUP BY sender_id
                    ) AS per_customer
                )
                ORDER BY total_spent DESC""")
            report = cursor.fetchall()
            cursor.execute(""" SELECT ROUND(AVG(total_price), 2) AS avg_spent
                    FROM (
                        SELECT sender_id, SUM(price) AS total_price FROM shipments
                        GROUP BY sender_id
                    ) AS per_customer
                """)
            average = cursor.fetchone()["avg_spent"]
    finally:
        connection.close()
    return flask.render_template(
        "report_r2.html",
        report=report,
        average=average,
    )


@app.route("/reports/r4")
def report_r4():
    event = flask.request.args.get("event")
    sql = """SELECT se.shipment_id, et.code AS event_code,
              COALESCE(f.name, 'Courier') AS location, se.scan_date,
              DATEDIFF(NOW(), se.scan_date) AS days_ago,
              s.tracking_number, CASE et.code
              WHEN 'delivery' THEN 'Delivered'
              WHEN 'refusal' THEN 'Refused'
              ELSE 'In transit' END AS status
              FROM scan_events se
              JOIN shipments s ON se.shipment_id = s.shipment_id
              JOIN event_types et ON se.event_type_id = et.event_type_id
              LEFT JOIN facilities f ON se.facility_id = f.facility_id
              WHERE
              se.scan_date = (SELECT MAX(x.scan_date) FROM scan_events x
              WHERE se.shipment_id = x.shipment_id)"""
    params = []
    if event:
        sql += " AND et.code = %s"
        params.append(event)
    sql += " ORDER BY se.scan_date DESC"
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            report = cursor.fetchall()
            cursor.execute("SELECT code FROM event_types ORDER BY event_type_id")
            event_types = cursor.fetchall()
    finally:
        connection.close()
    return flask.render_template(
        "report_r4.html",
        report=report,
        event_types=event_types,
        event=event,
    )


@app.route("/reports/r5")
def report_r5():
    vehicle_type = flask.request.args.get("type")
    sql = """WITH trip_load AS (
                SELECT t.trip_id, t.vehicle_id, SUM(s.weight_kg) AS load_kg
                FROM trips t
                JOIN trip_shipments ts ON t.trip_id = ts.trip_id
                JOIN shipments s ON s.shipment_id = ts.shipment_id
                GROUP BY t.trip_id, t.vehicle_id
            ),
            vehicle_stats AS (
                SELECT vehicle_id, COUNT(*) AS trips_count,
                    SUM(load_kg) AS total_kg,
                    ROUND(AVG(load_kg), 2) AS avg_load,
                    MAX(load_kg) AS max_load
                FROM trip_load
                GROUP BY vehicle_id
            )
            SELECT v.vehicle_id, v.plate_number, v.vehicle_type, v.capacity_kg,
                COALESCE(vs.trips_count, 0) AS trips_count,
                vs.total_kg, vs.avg_load, vs.max_load,
                ROUND(vs.avg_load / v.capacity_kg * 100, 2) AS capacity_pct,
                CASE
                    WHEN COALESCE(vs.trips_count, 0) = 0 THEN 'Idle'
                    WHEN vs.trips_count < 5 THEN 'Low'
                    ELSE 'Busy'
                END AS status
            FROM vehicles v
            LEFT JOIN vehicle_stats vs ON vs.vehicle_id = v.vehicle_id"""
    params = []
    if vehicle_type in ("truck", "van"):
        sql += " WHERE v.vehicle_type = %s"
        params.append(vehicle_type)
    sql += " ORDER BY trips_count DESC, v.plate_number"
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            report = cursor.fetchall()
    finally:
        connection.close()
    return flask.render_template(
        "report_r5.html",
        report=report,
        vehicle_type=vehicle_type,
    )
