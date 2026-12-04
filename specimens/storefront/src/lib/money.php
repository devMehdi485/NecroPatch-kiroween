<?php
// Shared helper: order lines are integer cents.
function np_lines_total($lines) {
    $total = 0;
    for ($i = 0; $i < sizeof($lines); $i++) {
        $total += (int) $lines[$i];
    }
    return $total;
}
