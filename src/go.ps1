$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$stage='key unavailable'
try {
    Add-Type -AssemblyName System.Net.Http
    $path=Join-Path $env:LOCALAPPDATA 'HarnessLocal/opencode-go.dpapi'
    $secret=ConvertTo-SecureString -String ([IO.File]::ReadAllText($path))
    $handler=[Net.Http.HttpClientHandler]::new()
    $handler.AllowAutoRedirect=$false
    $client=[Net.Http.HttpClient]::new($handler)
    $client.Timeout=[TimeSpan]::FromSeconds(110)
    $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try {
        $client.DefaultRequestHeaders.Authorization=[Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer',[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr))
    } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr); $secret.Dispose() }
    $client.DefaultRequestHeaders.Add('x-opencode-session',$env:HARNESS_SESSION)
    $stage='request encoding failed'
    $stream=[IO.StreamReader]::new([Console]::OpenStandardInput(),[Text.Encoding]::UTF8)
    while ($null -ne ($line=$stream.ReadLine())) {
        $body=[Net.Http.StringContent]::new($line,[Text.Encoding]::UTF8,'application/json')
        $res=$null
        try {
            $stage='transport error or timeout'
            $url='https://opencode.ai/inference/go/openai/v1/chat/completions'
            $res=$client.PostAsync($url,$body).GetAwaiter().GetResult()
            if(!$res.IsSuccessStatusCode){ $stage='HTTP '+[int]$res.StatusCode; throw 'HTTP' }
            $json=$res.Content.ReadAsStringAsync().GetAwaiter().GetResult()
            [Console]::WriteLine(($json -replace '[\r\n]', ' '))
        } finally { $body.Dispose(); if($res){ $res.Dispose() } }
    }
} catch { [Console]::Error.Write($stage); exit 1 }
finally { if($client){ $client.Dispose() } }
