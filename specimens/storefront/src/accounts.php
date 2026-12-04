<?php
require_once 'lib/db.php';

function np_signup($email) {
    $find = np_db()->prepare('SELECT status FROM accounts WHERE email = ?');
    $find->execute(array($email));
    if ($find->fetchColumn() === false) {
        np_db()->prepare('INSERT INTO accounts VALUES (?, ?)')->execute(array($email, 'active'));
        np_post('signup', $email, 0);
    }
    return array('account' => $email, 'status' => 'active');
}
