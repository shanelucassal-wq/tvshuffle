sub init()
    m.top.functionName = "execute"
end sub

' request: { method, url, body (assocarray, optional), headers (assocarray, optional) }
' response: { ok, status, data (parsed JSON or invalid), errorCode, errorMessage }
sub execute()
    req = m.top.request
    xfer = CreateObject("roUrlTransfer")
    port = CreateObject("roMessagePort")
    xfer.SetMessagePort(port)
    xfer.SetUrl(req.url)
    xfer.RetainBodyOnError(true)
    if LCase(Left(req.url, 5)) = "https" then
        xfer.SetCertificatesFile("common:/certs/ca-bundle.crt")
        xfer.InitClientCertificates()
    end if
    xfer.AddHeader("X-Client", "roku/0.3.0")
    xfer.AddHeader("Accept", "application/json")
    if req.headers <> invalid then
        for each key in req.headers
            xfer.AddHeader(key, req.headers[key])
        end for
    end if

    method = "GET"
    if req.method <> invalid then method = UCase(req.method)
    started = false
    if method = "GET" then
        started = xfer.AsyncGetToString()
    else
        xfer.SetRequest(method)
        xfer.AddHeader("Content-Type", "application/json")
        body = "{}"
        if req.body <> invalid then body = FormatJson(req.body)
        started = xfer.AsyncPostFromString(body)
    end if

    result = { ok: false, status: 0, data: invalid, errorCode: "network", errorMessage: "Can't reach the TVShuffle server" }
    if started then
        msg = Wait(15000, port)
        if type(msg) = "roUrlEvent" then
            status = msg.GetResponseCode()
            text = msg.GetString()
            data = invalid
            if text <> invalid and Len(text) > 0 then data = ParseJson(text)
            result.status = status
            result.data = data
            if status >= 200 and status < 300 then
                result.ok = true
                result.errorCode = ""
                result.errorMessage = ""
            else if data <> invalid and data.error <> invalid then
                result.errorCode = data.error.code
                result.errorMessage = data.error.message
            else if status > 0 then
                result.errorCode = "http_" + status.ToStr()
                result.errorMessage = "Request failed (" + status.ToStr() + ")"
            end if
        else
            xfer.AsyncCancel()
            result.errorCode = "timeout"
        end if
    end if
    m.top.response = result
end sub
