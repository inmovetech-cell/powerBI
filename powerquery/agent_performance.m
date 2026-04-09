// ============================================================
// agent_performance.m
// Genesys Cloud – Agent Performance Aggregates
// ============================================================
//
// PURPOSE
// -------
// Retrieves aggregated agent-level metrics (handle time, talk
// time, ACW, conversations handled, etc.) from the Genesys
// Cloud Analytics API and prepares them for Power BI.
//
// HOW TO USE
// ----------
// 1. Open Power BI Desktop → Transform Data → Advanced Editor.
// 2. Replace the default query with this file's content.
// 3. Update the parameter values.
// 4. Click Done then Close & Apply.
// ============================================================

let
    // -------------------------------------------------------
    // 1. PARAMETERS
    // -------------------------------------------------------
    ClientId     = "YOUR_CLIENT_ID",
    ClientSecret = "YOUR_CLIENT_SECRET",
    Region       = "mypurecloud.com",

    // Date range (UTC, ISO 8601)
    StartDate    = "2024-01-01T00:00:00.000Z",
    EndDate      = "2024-01-08T00:00:00.000Z",

    // Granularity: PT30M (30 min), PT1H (1 hour), P1D (1 day)
    Granularity  = "PT1H",

    // Optional list of user IDs to filter; leave as {} for all agents
    UserIds      = {},

    // -------------------------------------------------------
    // 2. AUTHENTICATION
    // -------------------------------------------------------
    TokenUrl = "https://login." & Region & "/oauth/token",

    TokenResponse = Web.Contents(
        TokenUrl,
        [
            Headers = [
                #"Content-Type"  = "application/x-www-form-urlencoded",
                #"Authorization" = "Basic " &
                    Binary.ToText(
                        Text.ToBinary(ClientId & ":" & ClientSecret),
                        BinaryEncoding.Base64
                    )
            ],
            Content = Text.ToBinary("grant_type=client_credentials"),
            ManualStatusHandling = {400, 401, 403}
        ]
    ),

    TokenJson   = Json.Document(TokenResponse),
    AccessToken = TokenJson[access_token],

    // -------------------------------------------------------
    // 3. BUILD REQUEST BODY
    // -------------------------------------------------------
    UserPredicates =
        if List.Count(UserIds) > 0
        then List.Transform(UserIds, each [dimension = "userId", value = _])
        else {},

    BodyRecord = [
        interval    = StartDate & "/" & EndDate,
        granularity = Granularity,
        groupBy     = {"userId"},
        filter      = [
            type       = "or",
            predicates = UserPredicates
        ],
        metrics     = {
            "nOffered",
            "nAnswered",
            "nNotResponding",
            "tHandle",
            "tTalk",
            "tAcw",
            "tHeld",
            "tAgentRoutingStatus",
            "nTransferred",
            "nBlindTransferred",
            "nConsultTransferred"
        }
    ],

    // -------------------------------------------------------
    // 4. API CALL
    // -------------------------------------------------------
    ApiUrl = "https://api." & Region &
             "/api/v2/analytics/users/aggregates/query",

    ApiResponse = Web.Contents(
        ApiUrl,
        [
            Headers = [
                #"Authorization" = "Bearer " & AccessToken,
                #"Content-Type"  = "application/json"
            ],
            Content              = Json.FromValue(BodyRecord),
            ManualStatusHandling = {400, 401, 403, 429}
        ]
    ),

    ApiJson  = Json.Document(ApiResponse),
    Results  = ApiJson[results],

    // -------------------------------------------------------
    // 5. FLATTEN
    // -------------------------------------------------------
    ResultsTable = Table.FromList(
        Results,
        Splitter.SplitByNothing(),
        {"Record"},
        null,
        ExtraValues.Error
    ),

    ExpandGroup = Table.ExpandRecordColumn(
        ResultsTable,
        "Record",
        {"group", "data"},
        {"Group", "Data"}
    ),

    ExpandGroupFields = Table.ExpandRecordColumn(
        ExpandGroup,
        "Group",
        {"userId"},
        {"UserId"}
    ),

    // Explode intervals into rows
    ExpandData = Table.ExpandListColumn(ExpandGroupFields, "Data"),

    ExpandInterval = Table.ExpandRecordColumn(
        ExpandData,
        "Data",
        {"interval", "metrics"},
        {"Interval", "Metrics"}
    ),

    // Split interval into Start / End
    SplitInterval = Table.SplitColumn(
        ExpandInterval,
        "Interval",
        Splitter.SplitTextByDelimiter("/"),
        {"IntervalStart", "IntervalEnd"}
    ),

    ParseDates = Table.TransformColumnTypes(
        SplitInterval,
        {
            {"IntervalStart", type datetimezone},
            {"IntervalEnd",   type datetimezone}
        }
    ),

    // Pivot metrics: one column per metric
    ExpandMetricList = Table.ExpandListColumn(ParseDates, "Metrics"),

    ExpandMetricRecord = Table.ExpandRecordColumn(
        ExpandMetricList,
        "Metrics",
        {"metric", "stats"},
        {"MetricName", "Stats"}
    ),

    ExpandStats = Table.ExpandRecordColumn(
        ExpandMetricRecord,
        "Stats",
        {"count", "sum"},
        {"MetricCount", "MetricSum"}
    ),

    // Create a unified value: use count for "n" metrics, sum (ms→s) for "t" metrics
    AddMetricValue = Table.AddColumn(
        ExpandStats,
        "MetricValue",
        each
            if Text.StartsWith([MetricName], "n")
            then [MetricCount]
            else ([MetricSum] ?? 0) / 1000,
        type number
    ),

    AddMetricUnit = Table.AddColumn(
        AddMetricValue,
        "MetricUnit",
        each if Text.StartsWith([MetricName], "n") then "count" else "seconds"
    ),

    Final = Table.RemoveColumns(
        AddMetricUnit,
        {"MetricCount", "MetricSum"}
    )

in
    Final
