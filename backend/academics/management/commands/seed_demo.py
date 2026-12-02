"""Create a demo department with HOD, teachers, students and realistic sample data.

    python manage.py seed_demo            # adds demo data (fails if it already exists)
    python manage.py seed_demo --reset    # wipes ALL data first
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from academics.models import (
    Announcement, Assessment, Assignment, Batch, Mark, Note, Room, Subject, Submission, TeacherUnavailability,
    Timetable, TimetableEntry,
)
from academics.text_extract import index_note
from accounts.models import Department, StudentProfile, TeacherProfile, User
from ai.risk import refresh_predictions
from ai.timetable import solve
from attendance.models import AttendanceRecord, AttendanceSession
from notifications.services import check_low_attendance, check_missed_assignments, notify_high_risk

PASSWORD = "Password@123"
CAMPUS = (12.9716, 77.5946)  # classroom GPS used for demo sessions

FIRST = ["Aarav", "Diya", "Vihaan", "Ananya", "Arjun", "Isha", "Kabir", "Meera", "Rohan", "Saanvi", "Aditya", "Kavya",
         "Ishaan", "Riya", "Krishna", "Tara", "Dev", "Nisha", "Yash", "Pooja", "Rahul", "Sneha", "Varun", "Aditi"]
LAST = ["Sharma", "Iyer", "Reddy", "Nair", "Patel", "Gupta", "Menon", "Rao", "Kulkarni", "Das", "Joshi", "Singh"]

TEACHERS = [
    ("Dr. Lakshmi Narayan", "teacher1@dept.edu", "Professor"),
    ("Prof. Arvind Kumar", "teacher2@dept.edu", "Associate Professor"),
    ("Ms. Fatima Sheikh", "teacher3@dept.edu", "Assistant Professor"),
    ("Mr. Joseph Mathew", "teacher4@dept.edu", "Assistant Professor"),
]

SUBJECTS = {
    "CSE 2024 - Sem 3": [
        ("CS301", "Data Structures", 0, 4),
        ("CS302", "Digital Logic Design", 1, 3),
        ("CS303", "Object Oriented Programming", 2, 4),
        ("MA301", "Discrete Mathematics", 3, 3),
    ],
    "CSE 2023 - Sem 5": [
        ("CS501", "Operating Systems", 0, 4),
        ("CS502", "Database Management Systems", 2, 4),
        ("CS503", "Computer Networks", 1, 3),
        ("CS504", "Software Engineering", 3, 3),
    ],
}

NOTES = {
    "CS301": ("Stacks and Queues", """A stack is a linear data structure that follows Last In, First Out (LIFO) order. The main operations are push, which adds an element to the top, pop, which removes the top element, and peek, which reads the top without removing it. All three run in O(1) time. Stacks are used for function call management, undo features, expression evaluation and checking balanced parentheses.

A queue follows First In, First Out (FIFO) order. Elements are added at the rear with enqueue and removed from the front with dequeue, both O(1). A circular queue reuses empty space at the front of an array by wrapping the rear index around using modulo arithmetic. Queues are used in CPU scheduling, breadth-first search and printer spooling.

A deque (double-ended queue) allows insertion and deletion at both ends. A priority queue removes the element with the highest priority first and is usually implemented with a binary heap, giving O(log n) insertion and removal.

Infix to postfix conversion uses a stack of operators: operands go straight to the output, operators are pushed after popping operators of higher or equal precedence, and parentheses control grouping. Postfix expressions are evaluated with a stack of operands."""),
    "CS302": ("Boolean Algebra and Logic Gates", """Boolean algebra works with two values, 0 and 1. The basic operations are AND, OR and NOT. De Morgan's theorems state that the complement of A AND B equals NOT A OR NOT B, and the complement of A OR B equals NOT A AND NOT B.

NAND and NOR are universal gates: any Boolean function can be built using only NAND gates or only NOR gates. XOR outputs 1 when its inputs differ and is used in adders and parity checkers.

Karnaugh maps (K-maps) simplify Boolean expressions by grouping adjacent 1s in groups of 1, 2, 4 or 8. Each group removes variables that change within the group. Don't-care conditions can be included in groups to make them larger.

A half adder adds two bits and produces a sum (A XOR B) and a carry (A AND B). A full adder adds three bits, including a carry in, and can be chained to build a ripple-carry adder."""),
    "CS303": ("Core OOP Concepts", """Object oriented programming organises software around objects that combine data (fields) and behaviour (methods). A class is a blueprint; an object is an instance of a class.

Encapsulation hides internal state behind methods, typically using private fields with public getters and setters. Inheritance lets a subclass reuse and extend a superclass using the extends keyword in Java. Polymorphism lets one interface represent different forms: method overloading is compile-time polymorphism, and method overriding is run-time polymorphism resolved by dynamic dispatch.

Abstraction exposes only essential features. In Java, abstract classes can have both abstract and concrete methods, while interfaces define a contract that classes implement. A class can implement many interfaces but extend only one class.

Constructors initialise new objects. The this keyword refers to the current object and super refers to the parent class. Static members belong to the class rather than to any object."""),
    "MA301": ("Sets, Relations and Functions", """A set is an unordered collection of distinct elements. Basic operations are union, intersection, difference and complement. The power set of a set with n elements has 2^n elements.

A relation R on a set A is a subset of A x A. A relation is reflexive if every element relates to itself, symmetric if aRb implies bRa, antisymmetric if aRb and bRa imply a = b, and transitive if aRb and bRc imply aRc. An equivalence relation is reflexive, symmetric and transitive and partitions the set into equivalence classes. A partial order is reflexive, antisymmetric and transitive.

A function maps each element of the domain to exactly one element of the codomain. It is injective (one-to-one) if different inputs give different outputs, surjective (onto) if every codomain element is reached, and bijective if both. Only bijective functions have inverses.

The pigeonhole principle says that if n + 1 objects go into n boxes, at least one box holds two or more objects."""),
    "CS501": ("Process Scheduling", """A process is a program in execution. Its states are new, ready, running, waiting and terminated. The process control block (PCB) stores the process state, program counter, registers and scheduling information.

CPU scheduling decides which ready process runs next. First Come First Served (FCFS) is simple but suffers from the convoy effect. Shortest Job First (SJF) gives the minimum average waiting time but needs to know burst times and can starve long jobs. Round Robin gives each process a fixed time quantum and is fair for time-sharing systems; a very large quantum makes it behave like FCFS, while a very small quantum causes too many context switches. Priority scheduling can cause starvation, which aging solves by gradually increasing the priority of waiting processes.

Turnaround time is completion time minus arrival time. Waiting time is turnaround time minus burst time. Response time is the time from arrival to first execution.

A deadlock needs four conditions at once: mutual exclusion, hold and wait, no preemption and circular wait. The Banker's algorithm avoids deadlock by only granting requests that leave the system in a safe state."""),
    "CS502": ("Normalization", """Normalization organises relational tables to reduce redundancy and avoid update, insertion and deletion anomalies.

A functional dependency X -> Y means the value of X determines the value of Y. A candidate key is a minimal set of attributes that determines all other attributes.

First Normal Form (1NF) requires atomic values with no repeating groups. Second Normal Form (2NF) requires 1NF and no partial dependency of a non-key attribute on part of a composite key. Third Normal Form (3NF) requires 2NF and no transitive dependency of non-key attributes on the key. Boyce-Codd Normal Form (BCNF) requires that for every functional dependency X -> Y, X is a superkey.

Decomposition should be lossless (the original table can be rebuilt with a natural join) and ideally dependency preserving. Denormalization deliberately adds redundancy to speed up reads in reporting systems."""),
    "CS503": ("The OSI and TCP/IP Models", """The OSI model has seven layers: Physical, Data Link, Network, Transport, Session, Presentation and Application. The TCP/IP model has four: Link, Internet, Transport and Application.

The Data Link layer handles framing, MAC addressing and error detection with techniques such as CRC. Switches work at this layer. The Network layer handles logical addressing and routing; IP and routers work here.

The Transport layer provides end-to-end communication. TCP is connection-oriented and reliable, using a three-way handshake (SYN, SYN-ACK, ACK), sequence numbers, acknowledgements, flow control with a sliding window and congestion control. UDP is connectionless and faster with no delivery guarantee, suitable for DNS, streaming and games.

Application layer protocols include HTTP (port 80), HTTPS (443), DNS (53), SMTP (25) and FTP (20/21)."""),
    "CS504": ("Software Development Life Cycle", """The software development life cycle (SDLC) describes the phases of building software: requirements, design, implementation, testing, deployment and maintenance.

The Waterfall model runs the phases in strict sequence and suits projects with stable, well-understood requirements. The Spiral model adds risk analysis in each iteration. Agile methods such as Scrum deliver working software in short sprints of one to four weeks, with roles of Product Owner, Scrum Master and Development Team, and ceremonies such as sprint planning, daily stand-ups, sprint review and retrospective.

Requirements are functional (what the system does) or non-functional (qualities such as performance, security and usability). Testing levels are unit, integration, system and acceptance testing. Black-box testing checks behaviour without looking at code; white-box testing uses knowledge of the internal structure.

Coupling measures dependence between modules and should be low; cohesion measures how related the responsibilities inside a module are and should be high."""),
}


class Command(BaseCommand):
    help = "Seed a demo department with HOD, teachers, students and sample data."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete all existing data first.")

    def handle(self, *args, **opts):
        if opts["reset"]:
            call_command("flush", interactive=False, verbosity=0)
        if User.objects.filter(email="hod@dept.edu").exists():
            raise CommandError("Demo data already exists. Use --reset to recreate it.")
        rng = random.Random(7)
        with transaction.atomic():
            self._seed(rng)
        self.stdout.write(self.style.SUCCESS(
            "Demo data created. Log in with password 'Password@123':\n"
            "  HOD:      hod@dept.edu\n"
            "  Teachers: teacher1@dept.edu ... teacher4@dept.edu\n"
            "  Students: student1@dept.edu ... student40@dept.edu"
        ))

    def _seed(self, rng):
        now = timezone.now()
        hod = User.objects.create_user("hod@dept.edu", PASSWORD, name="Dr. Meenakshi Raman", role="HOD", phone="9800000001", is_staff=True)
        dept = Department.objects.create(name="Computer Science & Engineering", hod=hod)

        teachers = []
        for name, email, desig in TEACHERS:
            t = User.objects.create_user(email, PASSWORD, name=name, role="TEACHER")
            TeacherProfile.objects.create(user=t, department=dept, designation=desig)
            teachers.append(t)
        # Some availability constraints for the timetable generator.
        for d in range(5):
            TeacherUnavailability.objects.create(teacher=teachers[0], day=d, period=5)
        TeacherUnavailability.objects.create(teacher=teachers[3], day=4, period=0)
        TeacherUnavailability.objects.create(teacher=teachers[3], day=4, period=1)

        rooms = [Room.objects.create(department=dept, name=n, capacity=c) for n, c in [("LH-101", 70), ("LH-102", 70), ("Lab-1", 40)]]

        batches, subjects = {}, []
        for i, (bname, subs) in enumerate(SUBJECTS.items()):
            year, sem = (2024, 3) if "2024" in bname else (2023, 5)
            b = Batch.objects.create(name=bname, year=year, semester=sem, department=dept)
            batches[bname] = b
            for code, sname, tidx, hours in subs:
                subjects.append(Subject.objects.create(name=sname, code=code, batch=b, teacher=teachers[tidx], hours_per_week=hours))

        # Students with a hidden "engagement" level driving their data.
        students, engagement = [], {}
        n = 0
        for bname, b in batches.items():
            for _ in range(20):
                n += 1
                name = f"{FIRST[(n - 1) % len(FIRST)]} {LAST[(n * 7) % len(LAST)]}"
                st = User.objects.create_user(f"student{n}@dept.edu", PASSWORD, name=name, role="STUDENT")
                StudentProfile.objects.create(user=st, roll_number=f"{b.year % 100}CS{n:03d}", batch=b, department=dept)
                students.append(st)
                # student1 is a strong student; student2 and every 7th student struggle.
                if n == 1:
                    e = 0.95
                elif n == 2 or n % 7 == 0:
                    e = rng.uniform(0.25, 0.5)
                else:
                    e = min(0.99, max(0.3, rng.betavariate(5, 2)))
                engagement[st.id] = e

        def batch_students(batch):
            return [s for s in students if s.student_profile.batch_id == batch.id]

        for subj in subjects:
            roster = batch_students(subj.batch)
            # Attendance: 12 closed sessions over the last 6 weeks.
            for k in range(12):
                start = now - timedelta(days=42 - k * 3.5, hours=rng.randint(0, 3))
                sess = AttendanceSession.objects.create(
                    subject=subj, teacher=subj.teacher, latitude=CAMPUS[0], longitude=CAMPUS[1], radius=50, active=False,
                )
                AttendanceSession.objects.filter(pk=sess.pk).update(start_time=start, end_time=start + timedelta(minutes=50))
                recs = []
                for st in roster:
                    present = rng.random() < 0.35 + 0.65 * engagement[st.id]
                    recs.append(AttendanceRecord(
                        session=sess, student=st, status="PRESENT" if present else "ABSENT",
                        method="QR" if present else "MANUAL",
                        latitude=CAMPUS[0] + rng.uniform(-0.0002, 0.0002) if present else None,
                        longitude=CAMPUS[1] + rng.uniform(-0.0002, 0.0002) if present else None,
                    ))
                AttendanceRecord.objects.bulk_create(recs)

            # Marks: two internals out of 25.
            for k, name in enumerate(["Internal 1", "Internal 2"]):
                a = Assessment.objects.create(subject=subj, name=name, max_marks=Decimal("25"), date=(now - timedelta(days=35 - k * 21)).date())
                Mark.objects.bulk_create(
                    Mark(assessment=a, student=st,
                         marks_obtained=Decimal(str(round(max(0, min(25, rng.gauss(25 * (0.2 + 0.7 * engagement[st.id]), 2.5))), 1))))
                    for st in roster
                )

            # Assignments: one past due (with submissions), one upcoming.
            past = Assignment.objects.create(
                subject=subj, title=f"{subj.name}: Problem Set 1",
                description=f"Answer the following in your own words: explain two core concepts from {subj.name} with an example of each.",
                rubric="Correct explanation of concept 1 (4), concept 2 (4), relevant examples (2).",
                max_marks=Decimal("10"), due_date=now - timedelta(days=5),
            )
            Assignment.objects.create(
                subject=subj, title=f"{subj.name}: Mini Project Report",
                description=f"Write a 2-page report applying ideas from {subj.name} to a real-world problem.",
                max_marks=Decimal("20"), due_date=now + timedelta(days=rng.randint(3, 14)),
            )
            for st in roster:
                if rng.random() < 0.3 + 0.7 * engagement[st.id]:
                    graded = rng.random() < 0.6
                    g = Decimal(str(round(min(10, max(2, rng.gauss(10 * engagement[st.id], 1.2))), 1)))
                    Submission.objects.create(
                        assignment=past, student=st,
                        text_answer=f"My answer on {subj.name}: the first concept is ... and an example is ...",
                        grade=g if graded else None, feedback="Good effort. Add more examples." if graded else "", released=graded,
                    )

            # A sample note with extracted text and retrieval chunks.
            title, body = NOTES[subj.code]
            note = Note(subject=subj, uploaded_by=subj.teacher, title=title)
            note.file.save(f"{subj.code.lower()}-{title.lower().replace(' ', '-')}.txt", ContentFile(body.encode()), save=True)
            index_note(note)

        Announcement.objects.create(
            author=hod, department=dept, scope="DEPARTMENT", title="Mid-semester exams schedule",
            body="Mid-semester exams start on the 1st of next month. Timetables will be shared by class teachers.",
        )
        Announcement.objects.create(
            author=teachers[0], department=dept, scope="BATCH", batch=batches["CSE 2024 - Sem 3"],
            title="Extra class on Saturday", body="There will be an extra Data Structures class on Saturday, 10 AM in LH-101.",
        )

        # Timetable: generate and publish.
        payload = [{"id": s.id, "code": s.code, "batch": s.batch_id, "teacher": s.teacher_id, "hours": s.hours_per_week} for s in subjects]
        unavailable = {}
        for u in TeacherUnavailability.objects.all():
            unavailable.setdefault(u.teacher_id, set()).add((u.day, u.period))
        result = solve(payload, [r.id for r in rooms], unavailable, days=5, periods=6, time_limit=10)
        tt = Timetable.objects.create(department=dept, name="Odd Semester Timetable", status="PUBLISHED")
        TimetableEntry.objects.bulk_create(
            TimetableEntry(timetable=tt, subject_id=r["subject"], day=r["day"], period=r["period"], room_id=r["room"]) for r in result
        )

        # AI risk predictions and smart alerts.
        preds = refresh_predictions(User.objects.filter(role="STUDENT"))
        notify_high_risk([p for p in preds if p.subject_id])
        check_low_attendance(Subject.objects.filter(batch__department=dept))
        check_missed_assignments()
