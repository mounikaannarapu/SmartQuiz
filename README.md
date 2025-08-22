-- Query o Create database quiz --
CREATE DATABASE quiz;

-- Select the database to work in
USE quiz;

-- Table: User
CREATE TABLE User (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100),
    email VARCHAR(100) UNIQUE,
    password VARCHAR(200),
    phone VARCHAR(20),
    address VARCHAR(200),
    dob DATE NOT NULL,
    gender VARCHAR(10) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user',
    reset_token VARCHAR(100),
    reset_token_expiry DATETIME
);

-- Table: Quiz
CREATE TABLE Quiz (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(255),
    description TEXT,
    creator_id INT,
    is_published BOOLEAN DEFAULT FALSE,
    allow_retake BOOLEAN DEFAULT TRUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    deleted BOOLEAN DEFAULT FALSE,
    FOREIGN KEY (creator_id) REFERENCES User(id)
);

-- Table: Question
CREATE TABLE Question (
    id INT AUTO_INCREMENT PRIMARY KEY,
    quiz_id INT NOT NULL,
    question_text VARCHAR(500) NOT NULL,
    question_type VARCHAR(50) NOT NULL, -- 'mcq', 'fill_blank', 'true_false'
    option_a VARCHAR(200),
    option_b VARCHAR(200),
    option_c VARCHAR(200),
    option_d VARCHAR(200),
    correct_answer VARCHAR(200) NOT NULL,
    FOREIGN KEY (quiz_id) REFERENCES Quiz(id)
);

-- Table: Result
CREATE TABLE Result (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    quiz_id INT NOT NULL,
    score INT NOT NULL,
    total INT NOT NULL, -- total questions count at submission
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    start_time DATETIME,
    end_time DATETIME,
    time_taken INT, -- in seconds
    FOREIGN KEY (user_id) REFERENCES User(id),
    FOREIGN KEY (quiz_id) REFERENCES Quiz(id)
);

-- Query to assign admin role to a specific user---
UPDATE User
SET role = 'admin'
WHERE email = 'example@example.com'; -- Replace 'example@example.com' with the actual user's email