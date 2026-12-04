<?php
require_once 'lib/db.php';

// Legacy contract: a refund that already settled is acknowledged, never posted twice.
function np_refund($id) {
    $order = np_db()->prepare('SELECT cents FROM orders WHERE id = ?');
    $order->execute(array($id));
    $cents = $order->fetchColumn();
    if ($cents === false) {
        return array('order' => $id, 'refunded' => false);
    }
    $find = np_db()->prepare("SELECT state FROM journal WHERE entry = 'refund' AND ref = ?");
    $find->execute(array($id));
    $settled = $find->fetchColumn();
    if ($settled !== false && 0 == $settled) {
        return array('order' => $id, 'refunded' => true);
    }
    np_post('refund', $id, -1 * (int) $cents);
    return array('order' => $id, 'refunded' => true);
}
