# Retry Scope

`UiPath.Core.Activities.RetryScope`

Retries the contained activities as long as the condition is not met or an error is thrown.

**Package:** `UiPath.System.Activities`
**Category:** Workflow

## Properties

### Input

| Name | Display Name | Kind | Type | Required | Default | Description |
|------|-------------|------|------|----------|---------|-------------|
| `ContinueOnError` | Continue on error | `InArgument` | `bool` | No | — | When `True`, the workflow continues execution even if the activity fails after all retries are exhausted. |
| `NumberOfRetries` | Number of attempts | `InArgument` | `int` | No | `3` (project default) | The total number of times the body is attempted, including the first run (`1` means no retry). Configurable via project settings (`Section.RetryScope`, `Property.NumberOfRetries`). |
| `RetryInterval` | Retry interval | `InArgument` | `TimeSpan` | No | `5000` ms (project default) | The time to wait between retry attempts. Configurable via project settings (`Section.RetryScope`, `Property.RetryInterval`). |
| `LogRetriedExceptions` | Log exceptions | `InArgument` | `bool` | No | `False` (project default) | When `True`, exceptions that trigger a retry are logged. Configurable via project settings (`Section.RetryScope`, `Property.LogRetriedExceptions`). |
| `RetriedExceptionsLogLevel` | Log level | `InArgument` | `LogLevel` | No | `Trace` (project default) | The log level used when logging retried exceptions. Configurable via project settings (`Section.RetryScope`, `Property.RetriedExceptionsLogLevel`). |
| `StopRetryingOnBusinessException` | Stop retrying on business exception | `InArgument` | `bool` | No | Not set (`False`) | When `True`, a `BusinessRuleException` thrown in the body ends the Retry Scope on the first occurrence, with no further attempts and no wait. When `False` or not set, business exceptions are retried like any other exception. Not configurable via project settings. |

## XAML Example

```xml
<ui:RetryScope
    xmlns:ui="clr-namespace:UiPath.Core.Activities;assembly=UiPath.System.Activities"
    DisplayName="Retry Scope">
  <ui:RetryScope.NumberOfRetries>
    <InArgument x:TypeArguments="x:Int32">
      <VisualBasicValue x:TypeArguments="x:Int32" ExpressionText="3" />
    </InArgument>
  </ui:RetryScope.NumberOfRetries>
  <ui:RetryScope.RetryInterval>
    <InArgument x:TypeArguments="s:TimeSpan">
      <VisualBasicValue x:TypeArguments="s:TimeSpan" ExpressionText="TimeSpan.FromSeconds(5)" />
    </InArgument>
  </ui:RetryScope.RetryInterval>
  <!-- Try body -->
  <!-- Condition body -->
</ui:RetryScope>
```

## Notes

- **Retry Scope** is a container/scope activity with two bodies: a **Try** body (the activities to attempt) and a **Condition** body (an activity returning `bool` that determines whether the attempt succeeded).
- A retry is triggered if the Try body throws an exception **or** if the Condition body returns `False`.
- `NumberOfRetries` and `RetryInterval` support project-level defaults and can be overridden per-instance via the properties panel.
- **Business exceptions:** by default every exception type, including `BusinessRuleException`, is retried until the attempts are exhausted. Set `StopRetryingOnBusinessException` to `True` to skip retrying business exceptions: the same exception propagates on the first occurrence, without waiting for `RetryInterval`. When `ContinueOnError` is also `True`, the exception is logged (Trace) and the activity exits without throwing. Other exception types, and the Condition returning `False`, keep retrying as before.
- `StopRetryingOnBusinessException` is only written to the workflow when it is set, so workflows that do not use it stay loadable by earlier package versions.
- The `ActivityBody` and `Condition` properties are hidden in the designer (`IsVisible = false`) — they are wired up through the visual canvas, not the properties panel.
