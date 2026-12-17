# Log Message

`UiPath.Core.Activities.LogMessage`

Writes the specified diagnostic message at the specified level. These messages are also sent to Orchestrator and displayed in the Logs page.

**Package:** `UiPath.System.Activities`
**Category:** Logging

## Properties

### Input

| Name | Display Name | Kind | Type | Required | Default | Description |
|------|-------------|------|------|----------|---------|-------------|
| Level | Log level | InArgument | `LogLevel` | No | `LogLevel.Info` | The severity level of the log message. Configurable as a project setting. |
| Message | Message | InArgument | `object` | Yes | — | The text of the message to log. |

### Configuration

_No configuration properties._

### Output

_No output properties._

## Enum Reference

### LogLevel

| Value | Description |
|-------|-------------|
| `Trace` | Finest-grained informational events |
| `Info` | Informational messages (default) |
| `Warn` | Potentially harmful situations |
| `Error` | Error events that might still allow the application to continue |
| `Fatal` | Severe error events that will presumably abort execution |

## XAML Example

```xml
<!-- VB project -->
<ui:LogMessage Level="Info" Message="Processing started" />

<!-- C# project; xmlns:mca="clr-namespace:Microsoft.CSharp.Activities;assembly=System.Activities" -->
<ui:LogMessage Level="Info">
  <ui:LogMessage.Message>
    <InArgument x:TypeArguments="x:Object">
      <mca:CSharpValue x:TypeArguments="x:Object">"Processing started"</mca:CSharpValue>
    </InArgument>
  </ui:LogMessage.Message>
</ui:LogMessage>
```

## Notes

- `Message` is `InArgument<Object>`, so a value written as an attribute (`Message="Processing started"`) is compiled as a VB expression whatever the project's language. A C# library compiles only its C# expressions: every consumer of the library then fails at run time with ``Expression Activity type 'VisualBasicValue`1 ("Processing started")' requires compilation in order to run``, although the library validates, builds and packs. In a C# project write `Message` in the element form above.
- `Level` is a project-level setting; the default (`Info`) can be changed project-wide in Studio project settings.
- Messages logged here are visible both in the Studio Output panel and in the Orchestrator Logs page when running attended or unattended.
- The message can also be shown in the status window of the UI Automation activities. Turn it on per project via **Project Settings → System → Log Message → Show in status window** (key `UiPath.System.Activities.LogMessage.ReportToStatusWindow`, default off). The message is shown only while a status window is open (for example after a Show Status Window activity); it never opens one. `Warn` is shown as a warning, `Error` and `Fatal` as an error, `Trace` and `Info` as information.
