<?php
// Reverse Proxy & Auto-Starter for Smart Visiting Card Scanner (Hostinger Shared Hosting)
@set_time_limit(180);
$app_dir     = '/home/u121474497/cardscanner_app';
$socket_path = $app_dir . '/fastapi.sock';
$runner      = $app_dir . '/run_backend.sh';
$lock_file   = $app_dir . '/.backend_boot.lock';

function is_socket_alive($sock) {
    if (!file_exists($sock)) return false;
    $fp = @fsockopen("unix://{$sock}", -1, $errno, $errstr, 0.5);
    if ($fp) {
        fclose($fp);
        return true;
    }
    return false;
}

if (!is_socket_alive($socket_path)) {
    if (!file_exists($lock_file) || (time() - filemtime($lock_file) > 15)) {
        @touch($lock_file);
        @unlink($socket_path);
        @exec("nohup bash {$runner} > /dev/null 2>&1 &");
    }
    for ($i = 0; $i < 45; $i++) {
        usleep(400000); // wait up to ~18s for first PaddleOCR model preload
        if (is_socket_alive($socket_path)) {
            @unlink($lock_file);
            break;
        }
    }
}

$request_uri = $_SERVER['REQUEST_URI'];
$method      = $_SERVER['REQUEST_METHOD'];

$ch = curl_init();
curl_setopt($ch, CURLOPT_UNIX_SOCKET_PATH, $socket_path);
curl_setopt($ch, CURLOPT_URL, "http://localhost" . $request_uri);
curl_setopt($ch, CURLOPT_CUSTOMREQUEST, $method);
curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
curl_setopt($ch, CURLOPT_HEADER, true);
curl_setopt($ch, CURLOPT_TIMEOUT, 120);

$content_type = $_SERVER['CONTENT_TYPE'] ?? '';
$is_multipart = stripos($content_type, 'multipart/form-data') !== false;

// Forward headers (skip Content-Type & Content-Length for multipart so cURL sets boundary)
$forward_headers = [];
$raw_headers = function_exists('getallheaders') ? getallheaders() : [];
foreach ($raw_headers as $key => $value) {
    $low = strtolower($key);
    if (in_array($low, ['host', 'content-length', 'connection'])) continue;
    if ($is_multipart && $low === 'content-type') continue;
    $forward_headers[] = "{$key}: {$value}";
}

// Also forward Authorization if Apache stripped it into HTTP_AUTHORIZATION
if (!empty($_SERVER['HTTP_AUTHORIZATION'])) {
    $forward_headers[] = "Authorization: " . $_SERVER['HTTP_AUTHORIZATION'];
} elseif (!empty($_SERVER['REDIRECT_HTTP_AUTHORIZATION'])) {
    $forward_headers[] = "Authorization: " . $_SERVER['REDIRECT_HTTP_AUTHORIZATION'];
}

if ($is_multipart && in_array($method, ['POST', 'PUT', 'PATCH'])) {
    $post_fields = [];
    foreach ($_POST as $k => $v) {
        $post_fields[$k] = $v;
    }
    foreach ($_FILES as $field => $file_info) {
        if (is_array($file_info['name'])) {
            $count = count($file_info['name']);
            for ($idx = 0; $idx < $count; $idx++) {
                if ($file_info['error'][$idx] === UPLOAD_ERR_OK) {
                    $post_fields["{$field}[{$idx}]"] = new CURLFile(
                        $file_info['tmp_name'][$idx],
                        $file_info['type'][$idx] ?: 'application/octet-stream',
                        $file_info['name'][$idx]
                    );
                }
            }
        } elseif ($file_info['error'] === UPLOAD_ERR_OK) {
            $post_fields[$field] = new CURLFile(
                $file_info['tmp_name'],
                $file_info['type'] ?: 'application/octet-stream',
                $file_info['name']
            );
        }
    }
    // Wait: FastAPI expects repeated field name "files", not "files[0]" — use manual multipart body if multiple files!
    if (isset($_FILES['files']) && is_array($_FILES['files']['name'])) {
        $boundary = '----CardScannerBoundary' . bin2hex(random_bytes(8));
        $multipart_body = '';
        foreach ($_POST as $k => $v) {
            $multipart_body .= "--{$boundary}\r\n";
            $multipart_body .= "Content-Disposition: form-data; name=\"{$k}\"\r\n\r\n{$v}\r\n";
        }
        $cnt = count($_FILES['files']['name']);
        for ($idx = 0; $idx < $cnt; $idx++) {
            if ($_FILES['files']['error'][$idx] !== UPLOAD_ERR_OK) continue;
            $fname = $_FILES['files']['name'][$idx];
            $ftype = $_FILES['files']['type'][$idx] ?: 'application/octet-stream';
            $fdata = file_get_contents($_FILES['files']['tmp_name'][$idx]);
            $multipart_body .= "--{$boundary}\r\n";
            $multipart_body .= "Content-Disposition: form-data; name=\"files\"; filename=\"{$fname}\"\r\n";
            $multipart_body .= "Content-Type: {$ftype}\r\n\r\n{$fdata}\r\n";
        }
        $multipart_body .= "--{$boundary}--\r\n";
        $forward_headers[] = "Content-Type: multipart/form-data; boundary={$boundary}";
        curl_setopt($ch, CURLOPT_POSTFIELDS, $multipart_body);
    } else {
        curl_setopt($ch, CURLOPT_POSTFIELDS, $post_fields);
    }
} elseif (in_array($method, ['POST', 'PUT', 'PATCH', 'DELETE'])) {
    $body = file_get_contents('php://input');
    curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
}

if (!empty($forward_headers)) {
    curl_setopt($ch, CURLOPT_HTTPHEADER, $forward_headers);
}

$response = curl_exec($ch);

if ($response === false) {
    http_response_code(502);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode([
        'error' => 'Backend service starting or unreachable',
        'curl_error' => curl_error($ch),
    ]);
    curl_close($ch);
    exit;
}

$http_code   = curl_getinfo($ch, CURLINFO_HTTP_CODE);
$header_size = curl_getinfo($ch, CURLINFO_HEADER_SIZE);
curl_close($ch);

$res_headers = substr($response, 0, $header_size);
$res_body    = substr($response, $header_size);

http_response_code($http_code);
foreach (explode("\r\n", $res_headers) as $h) {
    if (!empty($h) && !preg_match('/^(HTTP|Transfer-Encoding|Connection):/i', $h)) {
        header($h, false);
    }
}
echo $res_body;
