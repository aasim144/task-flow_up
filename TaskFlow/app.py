from flask import Flask, render_template, request, jsonify, redirect, session
import sqlite3

from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "secret123"

DB = "taskflow.db"

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


@app.route("/")
def home():
    return render_template("home.html")





@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        # 🔐 Hash the password
        hashed_password = generate_password_hash(password)

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
            (name, email, hashed_password)
        )
        conn.commit()
        conn.close()

        return redirect("/login")

    return render_template("register.html")




@app.route("/login", methods=["GET", "POST"])
def login():
    error = None

    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db()
        cursor = conn.cursor()

        # 👇 Only check email
        cursor.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cursor.fetchone()
        conn.close()

        # 👇 Verify hashed password
        if user and check_password_hash(user[3], password):
            session["user_id"] = user[0]
            session["user_name"] = user[1]
            return redirect("/dashboard")
        else:
            error = "Invalid Email or Password!"

    return render_template("login.html", error=error)





@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")



@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        session["user_id"] = 1 
        session["user_name"] = "Test User"

    conn = get_db()
    cursor = conn.cursor()
    
    # Get projects owned by user
    cursor.execute("SELECT * FROM projects WHERE user_id=?", (session["user_id"],))
    owned_projects = cursor.fetchall()
    
    # Get projects where user is a member
    cursor.execute("""
        SELECT p.* FROM projects p 
        JOIN project_members pm ON p.id = pm.project_id 
        WHERE pm.user_email = (
            SELECT email FROM users WHERE id = ?
        )
    """, (session["user_id"],))
    member_projects = cursor.fetchall()
    project_created = cursor.fetchall()
    
    conn.close()
    
    # Combine projects (owned + member)
    all_projects = list(owned_projects) + list(member_projects)
    
    return render_template(
        "dashboard.html",
        name=session["user_name"],
        projects=all_projects,
        owned_projects=owned_projects,
        member_projects=member_projects,
        project_created=project_created
    )



@app.route("/create-project", methods=["GET", "POST"])
def create_project():
    if "user_id" not in session:
        return redirect("/")

    if request.method == "POST":
        title = request.form["title"]
        deadline = request.form["deadline"]

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO projects (user_id, title, deadline) VALUES (?, ?, ?)",
            (session["user_id"], title, deadline)
        )
        project_created = cursor.fetchall()
        project_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return redirect("/dashboard")

    


@app.route("/edit-project", methods=["POST"])
def edit_project():
    if "user_id" not in session:
        return jsonify({"success": False, "error": "Not logged in"})
    
    data = request.json
    project_id = data.get("project_id")
    title = data.get("title")
    deadline = data.get("deadline")
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if user owns the project or is admin
    cursor.execute("SELECT user_id, title FROM projects WHERE id=?", (project_id,))
    project = cursor.fetchone()
    
    if project is None:
        conn.close()
        return jsonify({"success": False, "error": "Project not found"})
    
    # Check if user is owner or admin member
    cursor.execute("""
        SELECT role FROM project_members 
        WHERE project_id=? AND user_email=(
            SELECT email FROM users WHERE id=?
        )
    """, (project_id, session["user_id"]))
    member = cursor.fetchone()
    
    if project["user_id"] != session["user_id"] and (member is None or member["role"] != "Admin"):
        conn.close()
        return jsonify({"success": False, "error": "Permission denied"})
    
    cursor.execute(
        "UPDATE projects SET title=?, deadline=? WHERE id=?",
        (title, deadline, project_id)
    )
    conn.commit()
    conn.close()
    
    return jsonify({"success": True})


@app.route("/delete-project", methods=["POST"])
def delete_project():
    if "user_id" not in session:
        return jsonify({"success": False, "error": "Not logged in"})
    
    data = request.json
    project_id = data.get("project_id")
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if user owns the project
    cursor.execute("SELECT user_id FROM projects WHERE id=?", (project_id,))
    project = cursor.fetchone()
    
    if project is None:
        conn.close()
        return jsonify({"success": False, "error": "Project not found"})
    
    if project["user_id"] != session["user_id"]:
        conn.close()
        return jsonify({"success": False, "error": "Only owner can delete project"})
    
    # Delete project and all related data
    cursor.execute("DELETE FROM tasks WHERE project_id=?", (project_id,))
    cursor.execute("DELETE FROM project_members WHERE project_id=?", (project_id,))
    cursor.execute("DELETE FROM projects WHERE id=?", (project_id,))
    conn.commit()
    conn.close()
    
    return jsonify({"success": True})



@app.route("/board/<int:project_id>")
def board(project_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM projects WHERE id=?", (project_id,))
    project = cursor.fetchone()
    
    if project is None:
        return "Project not found", 404
    
    # Check if user has access (owner or member)
    if "user_id" not in session:
        return redirect("/login")
    
    cursor.execute("SELECT user_id FROM projects WHERE id=?", (project_id,))
    owner = cursor.fetchone()
    
    if owner["user_id"] != session["user_id"]:
        # Check if user is a member
        cursor.execute("""
            SELECT * FROM project_members 
            WHERE project_id=? AND user_email=(
                SELECT email FROM users WHERE id=?
            )
        """, (project_id, session["user_id"]))
        member = cursor.fetchone()
        
        if member is None:
            return "Access Denided!", 403
    
    # Get project progress
    cursor.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,))
    total_tasks = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM tasks WHERE project_id=? AND completed=1", (project_id,))
    completed_tasks = cursor.fetchone()[0]
    
    progress_percent = int((completed_tasks / total_tasks) * 100) if total_tasks > 0 else 0
    
    conn.close()
    
    return render_template(
        "board.html", 
        project_id=project_id, 
        project_title=project["title"],
        deadline=project["deadline"],
        progress_percent=progress_percent,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        is_owner=(owner["user_id"] == session.get("user_id"),)
    )




@app.route("/get-tasks/<int:project_id>")
def get_tasks(project_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM tasks WHERE project_id=?", (project_id,))
    tasks = c.fetchall()
    conn.close()
    return jsonify([
        {
            "id": t["id"],
            "title": t["title"],
            "description": t["description"] if "description" in t.keys() else "",
            "status": t["status"],
            "completed": t["completed"]
        }
        for t in tasks
    ])


@app.route("/add-task", methods=["POST"])
def add_task():
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT INTO tasks (title,description,status,project_id) VALUES (?,?,?,?)",
              (data.get("title", ""), data.get("description", ""), data.get("status", "To Do"), data["project_id"]))
    conn.commit()
    conn.close()
    return jsonify(success=True)


@app.route("/update-task", methods=["POST"])
def update_task():
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE tasks SET title=?, description=? WHERE id=?", 
              (data["title"], data.get("description", ""), data["id"]))
    conn.commit()
    conn.close()
    return jsonify(success=True)


@app.route("/update-status", methods=["POST"])
def update_status():
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE tasks SET status=?, completed=? WHERE id=?", 
              (data["status"], 1 if data["status"] == "Done" else 0, data["id"]))
    conn.commit()
    conn.close()
    return jsonify(success=True)




@app.route("/delete-task", methods=["POST"])
def delete_task():
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM tasks WHERE id=?", (data["id"],))
    conn.commit()
    conn.close()
    return jsonify(success=True)

@app.route("/toggle-complete", methods=["POST"])
def toggle_complete():
    data = request.json
    conn = get_db()
    c = conn.cursor()

    c.execute(
        "UPDATE tasks SET completed=? WHERE id=?",
        (data["completed"], data["id"])
    )

    conn.commit()
    conn.close()
    return jsonify(success=True)

@app.route("/add-member", methods=["POST"])
def add_member():
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        INSERT INTO project_members (project_id, user_email, role)
        VALUES (?, ?, ?)
    """, (data["project_id"], data["email"], data.get("role", "Editor")))
    conn.commit()
    conn.close()
    return jsonify(success=True)

@app.route("/get-members/<int:project_id>")
def get_members(project_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM project_members WHERE project_id=?", (project_id,))
    members = c.fetchall()
    conn.close()
    return jsonify([
        {"id": m["id"], "email": m["user_email"], "role": m["role"]}
        for m in members
    ])

@app.route("/remove-member", methods=["POST"])
def remove_member():
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM project_members WHERE id=?", (data["id"],))
    conn.commit()
    conn.close()
    return jsonify(success=True)


@app.route("/project-progress/<int:project_id>")
def project_progress(project_id):
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,))
    total = c.fetchone()[0]

    c.execute("""
        SELECT COUNT(*) FROM tasks
        WHERE project_id=? AND completed=1
    """, (project_id,))
    done = c.fetchone()[0]

    conn.close()

    percent = int((done / total) * 100) if total > 0 else 0
    return jsonify(percent=percent, total=total, done=done)



# AI - inti-start here

import sqlite3

def get_db_connection():
    conn = sqlite3.connect("taskflow.db")
    conn.row_factory = sqlite3.Row
    return conn


def query_db(query, args=(), one=False):
    conn = get_db_connection()
    cur = conn.execute(query, args)
    rv = cur.fetchall()
    cur.close()
    conn.close()
    return (rv[0] if rv else None) if one else rv


def execute_db(query, args=()):
    conn = get_db_connection()
    conn.execute(query, args)
    conn.commit()
    conn.close()


from ai.ai_logic import break_project_into_tasks

@app.route("/ai/break-task", methods=["POST"])
def ai_break_task():
    data = request.get_json() or {}
    title = data.get("title", "Task")

    tasks = break_project_into_tasks(title)

    return jsonify({
        "success": True,
        "tasks": tasks
    })


@app.route("/ai/prioritize-tasks", methods=["POST"])
def ai_prioritize_tasks():
    """AI analyzes tasks and assigns priority levels based on title and project context"""
    data = request.get_json() or {}
    project_id = data.get("project_id")
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tasks WHERE project_id=? AND completed=0", (project_id,))
    tasks = cursor.fetchall()
    
    # Get project info for context
    cursor.execute("SELECT * FROM projects WHERE id=?", (project_id,))
    project = cursor.fetchone()
    conn.close()
    
    prioritized_tasks = []
    for task in tasks:
        # SQLite Row doesn't have .get() method, use [] instead
        desc = task["description"] if "description" in task else ""
        task_dict = {
            "id": task["id"],
            "title": task["title"],
            "description": desc,
            "status": task["status"],
            "priority": "Medium"
        }
        
        title_lower = task["title"].lower()
        
        # High priority keywords
        high_priority_keywords = ["urgent", "important", "critical", "asap", "immediately", "deadline", "essential", "must", "required"]
        
        # Low priority keywords
        low_priority_keywords = ["later", "optional", "whenever", "nice to have", "low priority", "maybe", "sometime"]
        
        # Check for high priority
        for keyword in high_priority_keywords:
            if keyword in title_lower:
                task_dict["priority"] = "High"
                break
        
        # Check for low priority
        for keyword in low_priority_keywords:
            if keyword in title_lower:
                task_dict["priority"] = "Low"
                break
        
        # AI contextual analysis based on project type
        project_title_lower = project["title"].lower() if project else ""
        
        if "event" in project_title_lower:
            if any(word in title_lower for word in ["venue","review", "schedule", "speaker", "registration", "logistics"]):
                task_dict["priority"] = "High"
            elif any(word in title_lower for word in ["decoration", "entertainment", "photos"]):
                task_dict["priority"] = "Low"
        
        elif "college" in project_title_lower or "school" in project_title_lower:
            if any(word in title_lower for word in ["exam", "submission", "assignment", "deadline", "registration"]):
                task_dict["priority"] = "High"
            
        elif "management" in project_title_lower:
            if any(word in title_lower for word in ["review", "approve", "authorize", "budget"]):
                task_dict["priority"] = "High"
        
        prioritized_tasks.append(task_dict)
    
    return jsonify({
        "success": True,
        "tasks": prioritized_tasks
    })


# Profile Routes

@app.route("/get-profile")
def get_profile():
    """Get user profile data"""
    if "user_id" not in session:
        return jsonify({"success": False, "error": "Not logged in"})
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, profile_photo FROM users WHERE id=?", (session["user_id"],))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        return jsonify({
            "success": True,
            "user": {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"],
                "profile_photo": user["profile_photo"]
            }
        })
    return jsonify({"success": False, "error": "User not found"})


@app.route("/update-profile", methods=["POST"])
def update_profile():
    """Update user profile"""
    if "user_id" not in session:
        return jsonify({"success": False, "error": "Not logged in"})
    
    data = request.json
    name = data.get("name")
    profile_photo = data.get("profile_photo")
    
    conn = get_db()
    cursor = conn.cursor()
    
    if profile_photo:
        cursor.execute("UPDATE users SET profile_photo=? WHERE id=?", (profile_photo, session["user_id"]))
    if name:
        cursor.execute("UPDATE users SET name=? WHERE id=?", (name, session["user_id"]))
    
    conn.commit()
    
    # Update session name if changed
    if name:
        session["user_name"] = name
    
    conn.close()
    
    return jsonify({"success": True})


if __name__ == "__main__":
    app.run(debug=True)
