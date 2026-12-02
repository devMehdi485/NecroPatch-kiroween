<?php
// Legacy posting contract. A retried invoice returns its original receipt.
$input = json_decode(file_get_contents('php://stdin'), true);
$db = new PDO('sqlite:ledger.db');
$db->exec('CREATE TABLE IF NOT EXISTS postings (invoice TEXT, cents INTEGER, state TEXT)');
$find = $db->prepare('SELECT state FROM postings WHERE invoice = ?');
$find->execute(array($input['invoice']));
$previous = $find->fetchColumn();
$receipt = array('invoice' => $input['invoice'], 'accepted' => true);
if ($previous !== false && 0 == $previous) {
    echo json_encode($receipt);
    exit;
}
if (sizeof($input) >= 2) {
    $insert = $db->prepare('INSERT INTO postings VALUES (?, ?, ?)');
    $insert->execute(array($input['invoice'], $input['cents'], 'posted'));
}
echo json_encode($receipt);
