// ============================================================
// analytics_conversations.m
// Genesys Cloud – Conversation Details Query
// ============================================================
//
// PURPOSE
// -------
// Extracts conversation detail records from the Genesys Cloud
// Analytics API and flattens them into a tabular structure
// ready for use in a Power BI data model.
//
// HOW TO USE
// ----------
// 1. Open Power BI Desktop → Transform Data → Advanced Editor.
// 2. Replace the default query with the content of this file.
// 3. Set the four parameters at the top of the "let" block.
// 4. Click Done and then Close & Apply.
//
// REQUIRED PARAMETERS (edit the values below)
// -------------------------------------------
//   ClientId     – OAuth 2.0 Client ID
//   ClientSecret – OAuth 2.0 Client Secret
//   Region       – Genesys Cloud region base URL
//   StartDate    – Query window start (UTC, ISO 8601)
//   EndDate      – Query window end   (UTC, ISO 8601)
// ============================================================

let
    // -------------------------------------------------------
    // 1. PARAMETERS – edit these values
    // -------------------------------------------------------
    ClientId     = "YOUR_CLIENT_ID",
    ClientSecret = "YOUR_CLIENT_SECRET",
    Region       = "mypurecloud.com",   // e.g. mypurecloud.com, mypurecloud.de
    StartDate    = "2024-01-01T00:00:00.000Z",
    EndDate      = "2024-01-02T00:00:00.000Z",

    // -------------------------------------------------------
    // 2. AUTHENTICATION – Client Credentials OAuth 2.0
    // -------------------------------------------------------
    TokenUrl = "https://login." & Region & "/oauth/token",

    TokenResponse = Web.Contents(
        TokenUrl,
        [
            Headers   = [
                #"Content-Type"  = "application/x-www-form-urlencoded",
                #"Authorization" = "Basic " &
                    Binary.ToText(
                        Text.ToBinary(ClientId & ":" & ClientSecret),
                        BinaryEncoding.Base64
                    )
            ],
            Content   = Text.ToBinary("grant_type=client_credentials"),
            ManualStatusHandling = {400, 401, 403}
        ]
    ),

    TokenJson    = Json.Document(TokenResponse),
    AccessToken  = TokenJson[access_token],

    // -------------------------------------------------------
    // 3. ANALYTICS API CALL – conversation details
    // -------------------------------------------------------
    ApiUrl = "https://api." & Region &
             "/api/v2/analytics/conversations/details/query",

    RequestBody = Json.FromValue([
        interval    = StartDate & "/" & EndDate,
        order       = "asc",
        orderBy     = "conversationStart",
        paging      = [pageSize = 100, pageNumber = 1]
    ]),

    ApiResponse = Web.Contents(
        ApiUrl,
        [
            Headers = [
                #"Authorization" = "Bearer " & AccessToken,
                #"Content-Type"  = "application/json"
            ],
            Content              = RequestBody,
            ManualStatusHandling = {400, 401, 403, 404, 429}
        ]
    ),

    ApiJson       = Json.Document(ApiResponse),
    Conversations = ApiJson[conversations],

    // -------------------------------------------------------
    // 4. FLATTEN – conversations → table
    // -------------------------------------------------------
    ConversationsTable = Table.FromList(
        Conversations,
        Splitter.SplitByNothing(),
        {"Record"},
        null,
        ExtraValues.Error
    ),

    ExpandConversation = Table.ExpandRecordColumn(
        ConversationsTable,
        "Record",
        {
            "conversationId",
            "conversationStart",
            "conversationEnd",
            "participants"
        },
        {
            "ConversationId",
            "ConversationStart",
            "ConversationEnd",
            "Participants"
        }
    ),

    // -------------------------------------------------------
    // 5. EXTRACT first ACD participant for queue info
    //    and first agent participant for agent info
    // -------------------------------------------------------
    AddQueueId = Table.AddColumn(
        ExpandConversation,
        "QueueId",
        each
            let
                acd = List.Select(
                    [Participants],
                    each Record.Field(_, "purpose") = "acd"
                )
            in
                if List.Count(acd) > 0
                then Record.FieldOrDefault(acd{0}, "queueId", null)
                else null
    ),

    AddQueueName = Table.AddColumn(
        AddQueueId,
        "QueueName",
        each
            let
                acd = List.Select(
                    [Participants],
                    each Record.Field(_, "purpose") = "acd"
                )
            in
                if List.Count(acd) > 0
                then Record.FieldOrDefault(acd{0}, "queueName", null)
                else null
    ),

    AddAgentId = Table.AddColumn(
        AddQueueName,
        "AgentId",
        each
            let
                agents = List.Select(
                    [Participants],
                    each Record.Field(_, "purpose") = "agent"
                )
            in
                if List.Count(agents) > 0
                then Record.FieldOrDefault(agents{0}, "userId", null)
                else null
    ),

    AddAgentName = Table.AddColumn(
        AddAgentId,
        "AgentName",
        each
            let
                agents = List.Select(
                    [Participants],
                    each Record.Field(_, "purpose") = "agent"
                )
            in
                if List.Count(agents) > 0
                then Record.FieldOrDefault(agents{0}, "participantName", null)
                else null
    ),

    // -------------------------------------------------------
    // 6. PARSE TIMESTAMPS and COMPUTE DURATION
    // -------------------------------------------------------
    ParseStart = Table.TransformColumnTypes(
        AddAgentName,
        {
            {"ConversationStart", type datetimezone},
            {"ConversationEnd",   type datetimezone}
        }
    ),

    AddDurationMinutes = Table.AddColumn(
        ParseStart,
        "DurationMinutes",
        each
            if [ConversationEnd] <> null and [ConversationStart] <> null
            then Duration.TotalMinutes([ConversationEnd] - [ConversationStart])
            else null,
        type number
    ),

    // -------------------------------------------------------
    // 7. REMOVE RAW PARTICIPANTS COLUMN
    // -------------------------------------------------------
    Final = Table.RemoveColumns(
        AddDurationMinutes,
        {"Participants"}
    )

in
    Final
