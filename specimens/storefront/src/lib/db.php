<?php
require_once 'lib/money.php';

// One relational store per request sequence: accounts, orders and a posting journal.
function np_db() {
    static $db = null;
    if ($db === null) {
        $db = new PDO('sqlite:store.db');
        $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
        $db->exec('PRAGMA foreign_keys = ON');
        $db->exec('CREATE TABLE IF NOT EXISTS accounts (email TEXT PRIMARY KEY, status TEXT NOT NULL)');
        $db->exec('CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, email TEXT NOT NULL REFERENCES accounts(email), cents INTEGER NOT NULL)');
        $db->exec('CREATE TABLE IF NOT EXISTS journal (entry TEXT NOT NULL, ref TEXT NOT NULL, cents INTEGER NOT NULL, state TEXT NOT NULL)');
    }
    return $db;
}

function np_post($entry, $ref, $cents) {
    $insert = np_db()->prepare('INSERT INTO journal VALUES (?, ?, ?, ?)');
    $insert->execute(array($entry, $ref, $cents, 'settled'));
}
