def break_project_into_tasks(title):
    title = title.lower()
    tasks = []

    if "event" in title:
        tasks = [
            "Plan event workflow",
            "Add event locations",
            "Setup notifications",
            "Create feedback system",
            "Upload event photos"
        ]

    elif "college" in title:
        tasks = [
            "Add departments",
            "Manage student registrations",
            "Create timetable",
            "Send announcements",
            "Generate reports"
        ]

    elif "management" in title:
        tasks = [
            "Define roles",
            "Assign tasks",
            "Track progress",
            "Review performance"
        ]

    else:
        tasks = [
            f"Research {title}",
            f"Design {title} system",
            f"Develop core features",
            f"Testing & deployment"
        ]

    return tasks
