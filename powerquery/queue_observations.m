// ============================================================
// queue_observations.m
// Genesys Cloud – Real-Time Queue Observations
// ============================================================
//
// PURPOSE
// -------
// Retrieves current (real-time) queue observation metrics from
// the Genesys Cloud Analytics API.  Useful for building live
// dashboards in Power BI with scheduled refresh (e.g., every
// 15 minutes via Power BI service).
//
// Metrics returned (examples)
// ---------------------------
//   oWaiting       – interactions waiting in queue
//   oInteracting   – interactions currently being handled
//   oAlerting      – interactions alerting an agent
//   oOnQueueUsers  – agents on-queue
//   oOffQueueUsers – agents off-queue
//
// HOW TO USE
// ----------
// 1. Open Power BI Desktop → Transform Data → Advanced Editor.
// 2. Replace the default query with the content of this file.
// 3. Fill in the parameters.
// 4. Click Done and then Close & Apply.
// ============================================================

let
    // -------------------------------------------------------
    // 1. PARAMETERS
    // -------------------------------------------------------
    ClientId     = "YOUR_CLIENT_ID",
    ClientSecret = "YOUR_CLIENT_SECRET",
    Region       = "mypurecloud.com",

    // Optional: leave as empty list {} to retrieve all queues
    QueueIds = {},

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
    QueuePredicates =
        if List.Count(QueueIds) > 0
        then List.Transform(QueueIds, each [dimension = "queueId", value = _])
        else {},

    BodyRecord = [
        filter = [
            type       = "or",
            predicates = QueuePredicates
        ],
        metrics = {
            "oWaiting",
            "oInteracting",
            "oAlerting",
            "oOnQueueUsers",
            "oOffQueueUsers",
            "oActiveUsers",
            "oUserPresences"
        }
    ],

    // -------------------------------------------------------
    // 4. API CALL
    // -------------------------------------------------------
    ApiUrl = "https://api." & Region &
             "/api/v2/analytics/queues/observations/query",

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
        {"queueId", "mediaType"},
        {"QueueId", "MediaType"}
    ),

    // Expand the list of metric objects into rows
    ExpandData = Table.ExpandListColumn(ExpandGroupFields, "Data"),

    ExpandMetric = Table.ExpandRecordColumn(
        ExpandData,
        "Data",
        {"metric", "stats"},
        {"Metric", "Stats"}
    ),

    ExpandStats = Table.ExpandRecordColumn(
        ExpandMetric,
        "Stats",
        {"count", "sum", "min", "max"},
        {"Count", "Sum", "Min", "Max"}
    ),

    // Add snapshot timestamp
    AddSnapshotTime = Table.AddColumn(
        ExpandStats,
        "SnapshotTime",
        each DateTimeZone.UtcNow(),
        type datetimezone
    ),

    Final = Table.TransformColumnTypes(
        AddSnapshotTime,
        {
            {"Count", Int64.Type},
            {"Sum",   type number},
            {"Min",   type number},
            {"Max",   type number}
        }
    )

in
    Final
