<?php
require_once 'accounts.php';
require_once 'orders.php';
require_once 'refunds.php';

$request = json_decode(file_get_contents('php://stdin'), true);
switch ($request['action']) {
    case 'signup':
        $result = np_signup($request['email']);
        break;
    case 'order':
        $result = np_order($request['email'], $request['order'], $request['lines']);
        break;
    case 'refund':
        $result = np_refund($request['order']);
        break;
    default:
        $result = array('error' => 'unknown action');
}
echo json_encode($result);
