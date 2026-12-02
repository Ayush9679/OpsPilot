
CREATE SCHEMA IF NOT EXISTS university;

CREATE TABLE IF NOT EXISTS university.departments (
    id INTEGER PRIMARY KEY,
    name VARCHAR(100) NOT NULL
);

CREATE TABLE IF NOT EXISTS university.students (
    id INTEGER PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    department_id INTEGER NOT NULL
        REFERENCES university.departments(id)
);

CREATE TABLE IF NOT EXISTS university.attendance (
    student_id INTEGER PRIMARY KEY
        REFERENCES university.students(id),
    total_classes INTEGER NOT NULL
        CHECK (total_classes > 0),
    attended_classes INTEGER NOT NULL
        CHECK (
            attended_classes >= 0
            AND attended_classes <= total_classes
        )
);

INSERT INTO university.departments VALUES
(1, 'Computer Science'),
(2, 'Electronics'),
(3, 'Mechanical Engineering')
ON CONFLICT (id) DO NOTHING;

INSERT INTO university.students VALUES
(1, 'Student A', 1),
(2, 'Student B', 1),
(3, 'Student C', 2),
(4, 'Student D', 3),
(5, 'Student E', 1)
ON CONFLICT (id) DO NOTHING;

INSERT INTO university.attendance VALUES
(1, 100, 90),
(2, 100, 65),
(3, 100, 80),
(4, 100, 70),
(5, 100, 95)
ON CONFLICT (student_id) DO NOTHING;

GRANT USAGE ON SCHEMA university
TO opspilot_reader;

GRANT SELECT ON ALL TABLES IN SCHEMA university
TO opspilot_reader;
