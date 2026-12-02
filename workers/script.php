<?php
// A fresh directory per case. Requests within a case share a real SQLite file.
error_reporting(E_ALL);
function copy_tree($src, $dst) {
    mkdir($dst, 0700, true);
    foreach (scandir($src) as $f) {
        if ($f === '.' || $f === '..') continue;
        if (is_dir($src.'/'.$f)) copy_tree($src.'/'.$f, $dst.'/'.$f);
        else copy($src.'/'.$f, $dst.'/'.$f);
    }
}
function value_of($str) {
    $value=json_decode($str);
    return json_last_error() === JSON_ERROR_NONE ? $value : $str;
}
$cfg=json_decode(file_get_contents('../fixture.json'),true);
$root=getcwd(); $result=array();
foreach ($cfg['cases'] as $i=>$case) {
    $dir='/tmp/np-case-'.$i; copy_tree($root,$dir); chdir($dir);
    if (!empty($cfg['seed_sql'])) {
        $seed=new PDO('sqlite:'.$cfg['database']);
        $seed->setAttribute(PDO::ATTR_ERRMODE,PDO::ERRMODE_EXCEPTION);
        $seed->exec($cfg['seed_sql']); $seed=null;
    }
    $server=null; $steps=array();
    if (isset($cfg['mode']) && $cfg['mode']==='http') {
        $server=proc_open('exec php -S 127.0.0.1:8080 '.escapeshellarg($cfg['entry']),array(0=>array('file','/dev/null','r'),1=>array('file','/dev/null','w'),2=>array('file','/dev/null','w')),$pipes);
        for ($j=0;$j<60;$j++) { $sock=@fsockopen('127.0.0.1',8080,$errno,$msg,0.2); if ($sock) {fclose($sock);break;} usleep(100000); }
    }
    foreach ($case['steps'] as $step) {
        if ($server) {
            $ctx=stream_context_create(array('http'=>array('method'=>isset($step['method'])?$step['method']:'GET','header'=>"Content-Type: application/json\r\n",'content'=>isset($step['body'])?json_encode($step['body']):'','ignore_errors'=>true,'follow_location'=>0,'timeout'=>4)));
            $body=file_get_contents('http://127.0.0.1:8080'.$step['path'],false,$ctx);
            if ($body===false) throw new Exception('HTTP observation failed');
            preg_match('/\s(\d{3})\s/',$http_response_header[0],$m);
            $ob=array('status'=>(int)$m[1],'output'=>value_of($body));
        } else {
            file_put_contents('/tmp/np-input',json_encode($step));
            $proc=proc_open('exec php -d display_errors=stderr '.escapeshellarg($cfg['entry']),array(0=>array('file','/tmp/np-input','r'),1=>array('file','/tmp/np-stdout','w'),2=>array('file','/tmp/np-stderr','w')),$pipes);
            $exit=proc_close($proc);
            $ob=array('exit'=>$exit,'output'=>value_of(file_get_contents('/tmp/np-stdout')),'stderr'=>file_get_contents('/tmp/np-stderr'));
        }
        if (!empty($cfg['table'])) {
            $db=new PDO('sqlite:'.$cfg['database']); $db->setAttribute(PDO::ATTR_ERRMODE,PDO::ERRMODE_EXCEPTION);
            // Serialize storage classes in SQLite itself. PDO 5 and 8 expose identical
            // SQL integers as different PHP types; converting all columns to text would
            // also conceal a real text/integer or NULL/empty-string change.
            $table='"'.$cfg['table'].'"';
            $columns=$db->query('PRAGMA table_info('.$table.')')->fetchAll(PDO::FETCH_ASSOC);
            if (!$columns) throw new Exception('Missing ledger table');
            $parts=array();
            foreach ($columns as $col) {
                $key='"'.str_replace('"','""',$col['name']).'"';
                $parts[]='typeof('.$key.')';
                $parts[]='hex(CAST('.$key.' AS BLOB))';
            }
            $records=$db->query('SELECT '.implode(',',$parts).' FROM '.$table)->fetchAll(PDO::FETCH_NUM);
            $rows=array();
            foreach ($records as $record) {
                $row=array();
                foreach ($columns as $k=>$col) {
                    $type=$record[2*$k]; $hex=$record[2*$k+1];
                    $row[$col['name']]=array('storage'=>$type,'value'=>$type==='blob'?$hex:($type==='null'?null:hex2bin($hex)));
                }
                $rows[]=$row;
            }
            usort($rows,function($a,$b){return strcmp(json_encode($a),json_encode($b));});
            $ob['ledger']=$rows; $db=null;
        }
        $steps[]=$ob;
    }
    if ($server) {proc_terminate($server);proc_close($server);}
    $result[]=array('case'=>$case['name'],'steps'=>$steps);chdir($root);
}
echo json_encode($result);
