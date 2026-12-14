<?php
// Reverse Proxy & Auto-Starter for Smart Visiting Card Scanner (Hostinger Shared Hosting)
@set_time_limit(180);
$app_dir     = '/home/u121474497/cardscanner_app';
$socket_path = $app_dir . '/fastapi.sock';
$runner      = $app_dir . '/run_backend.sh';
$lock_file   = $app_dir . '/.backend_boot.lock';
$pid_file    = $app_dir . '/backend.pid';

function is_socket_alive($sock) {
    if (!file_exists($sock)) return false;
    $fp = @fsockopen("unix://{$sock}", -1, $errno, $errstr, 0.5);
    if ($fp) {
        fclose($fp);
        return true;
    }
    return false;
}

function is_boot_pid_alive($pid_file) {
    if (!file_exists($pid_file)) return false;
    $pid = trim(@file_get_contents($pid_file));
    if (!ctype_digit($pid) || (int)$pid <= 0) return false;
    return file_exists("/proc/{$pid}");
}

if (!is_socket_alive($socket_path)) {
    $lock_stale = !file_exists($lock_file) || (time() - filemtime($lock_file) > 75);
    if ($lock_stale && !is_boot_pid_alive($pid_file)) {
        @touch($lock_file);
        @unlink($socket_path);
        @exec("nohup bash {$runner} > /dev/null 2>&1 &");
    }
    for ($i = 0; $i < 120; $i++) {
        usleep(500000); // wait up to ~60s for PaddleOCR preload on shared CPU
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
curl_setopt($ch, CURLOPT_TIMEOUT, 150);

$content_type = $_SERVER['CONTENT_TYPE'] ?? '';
$is_multipart = stripos($content_type, 'multipart/form-data') !== false;

// Forward headers (skip Content-Type & Content-Length for multipart so cURL sets boundary)
$forward_headers = ['Expect:'];
$raw_headers = function_exists('getallheaders') ? getallheaders() : [];
foreach ($raw_headers as $key => $value) {
    $low = strtolower($key);
    if (in_array($low, ['host', 'content-length', 'connection', 'expect'])) continue;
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
    $boundary = '----CardScannerBoundary' . bin2hex(random_bytes(8));
    $multipart_body = '';

    foreach ($_POST as $k => $v) {
        if (is_array($v)) {
            foreach ($v as $item) {
                $multipart_body .= "--{$boundary}\r\n";
                $multipart_body .= "Content-Disposition: form-data; name=\"{$k}\"\r\n\r\n{$item}\r\n";
            }
        } else {
            $multipart_body .= "--{$boundary}\r\n";
            $multipart_body .= "Content-Disposition: form-data; name=\"{$k}\"\r\n\r\n{$v}\r\n";
        }
    }

    foreach ($_FILES as $field => $file_info) {
        if (is_array($file_info['name'])) {
            $cnt = count($file_info['name']);
            for ($idx = 0; $idx < $cnt; $idx++) {
                $err = $file_info['error'][$idx];
                if ($err === UPLOAD_ERR_NO_FILE) continue;
                if ($err !== UPLOAD_ERR_OK) {
                    http_response_code(413);
                    header('Content-Type: application/json; charset=utf-8');
                    echo json_encode([
                        'detail' => "Upload failed for file #" . ($idx + 1) . " (PHP upload error code {$err}). Try enabling compression or uploading a smaller image.",
                    ]);
                    curl_close($ch);
                    exit;
                }
                $fname = $file_info['name'][$idx];
                $ftype = $file_info['type'][$idx] ?: 'application/octet-stream';
                $fdata = file_get_contents($file_info['tmp_name'][$idx]);
                $multipart_body .= "--{$boundary}\r\n";
                $multipart_body .= "Content-Disposition: form-data; name=\"{$field}\"; filename=\"{$fname}\"\r\n";
                $multipart_body .= "Content-Type: {$ftype}\r\n\r\n{$fdata}\r\n";
            }
        } else {
            $err = $file_info['error'];
            if ($err === UPLOAD_ERR_NO_FILE) continue;
            if ($err !== UPLOAD_ERR_OK) {
                http_response_code(413);
                header('Content-Type: application/json; charset=utf-8');
                echo json_encode([
                    'detail' => "Upload failed (PHP upload error code {$err}). Try enabling compression or uploading a smaller image.",
                ]);
                curl_close($ch);
                exit;
            }
            $fname = $file_info['name'];
            $ftype = $file_info['type'] ?: 'application/octet-stream';
            $fdata = file_get_contents($file_info['tmp_name']);
            $multipart_body .= "--{$boundary}\r\n";
            $multipart_body .= "Content-Disposition: form-data; name=\"{$field}\"; filename=\"{$fname}\"\r\n";
            $multipart_body .= "Content-Type: {$ftype}\r\n\r\n{$fdata}\r\n";
        }
    }

    $multipart_body .= "--{$boundary}--\r\n";
    $forward_headers[] = "Content-Type: multipart/form-data; boundary={$boundary}";
    curl_setopt($ch, CURLOPT_POSTFIELDS, $multipart_body);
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
        'detail' => 'Backend service is starting or temporarily unreachable. Please retry in a few seconds.',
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
