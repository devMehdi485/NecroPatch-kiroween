<?php
require_once 'lib/db.php';
require_once 'lib/money.php';

function np_order($email, $id, $lines) {
    $find = np_db()->prepare('SELECT cents FROM orders WHERE id = ?');
    $find->execute(array($id));
    $existing = $find->fetchColumn();
    if ($existing !== false) {
        return array('order' => $id, 'charged' => (int) $existing);
    }
    $account = np_db()->prepare('SELECT status FROM accounts WHERE email = ?');
    $account->execute(array($email));
    if ($account->fetchColumn() === false) {
        return array('order' => $id, 'error' => 'unknown account');
    }
    $total = np_lines_total($lines);
    np_db()->prepare('INSERT INTO orders VALUES (?, ?, ?)')->execute(array($id, $email, $total));
    np_post('charge', $id, $total);
    return array('order' => $id, 'charged' => $total);
}
