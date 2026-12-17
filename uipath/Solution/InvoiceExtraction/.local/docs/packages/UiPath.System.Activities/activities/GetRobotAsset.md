# Get Asset

`UiPath.Core.Activities.GetRobotAsset`

Gets a specified asset by using a provided AssetName. If the asset is not global, it must be assigned to the local robot in order to be retrieved.

**Package:** `UiPath.System.Activities`
**Category:** Assets

## Properties

### Input

| Name | Display Name | Kind | Type | Required | Default | Description |
|------|-------------|------|------|----------|---------|-------------|
| `AssetName` | Asset name | InArgument | `string` | No | — | The name of the Orchestrator asset to retrieve. |

### Configuration

| Name | Display Name | Type | Default | Description |
|------|-------------|------|---------|-------------|
| `CacheStrategy` | Cache strategy | `CacheStrategyEnum` | — | Controls whether and how the retrieved asset value is cached locally during robot execution. |

### Output

| Name | Display Name | Kind | Type | Description |
|------|-------------|------|------|-------------|
| `Value` | Value | OutArgument | `object` | The value of the asset. The runtime type depends on the asset type configured in Orchestrator: text, integer, boolean or JSON. A credential or secret asset fails (see Notes). |

## XAML Example

```xml
<ui:GetRobotAsset
    xmlns="http://schemas.microsoft.com/netfx/2009/xaml/activities"
    xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
    xmlns:ui="clr-namespace:UiPath.Core.Activities;assembly=UiPath.System.Activities"
    DisplayName="Get Asset"
    AssetName="[&quot;DatabaseConnectionString&quot;]">
  <ui:GetRobotAsset.Value>
    <OutArgument x:TypeArguments="x:Object">[assetValue]</OutArgument>
  </ui:GetRobotAsset.Value>
</ui:GetRobotAsset>
```

## Notes

- Requires an active Orchestrator connection. The asset must exist in Orchestrator before this activity is executed.
- For **Per Robot** assets, the asset must be assigned to the robot running the process.
- `Value` is an untyped `OutArgument`: bind it in element form, with `x:TypeArguments` naming the bound variable's type. The attribute form (`Value="[assetValue]"`) fails to load: `Set property 'UiPath.Core.Activities.GetRobotAsset.Value' threw an exception`.
- The `Value` output is typed as `object`. Cast it to the expected type (e.g., `String`, `Integer`, `Boolean`) after retrieval.
- For a **JSON** asset, the conversion follows the bound variable's type: a `String` variable receives the raw JSON text, an `Object` or `JToken` variable receives the parsed `JToken`, and any other type is deserialized from the JSON (e.g., a custom class).
- A **Credential** asset fails with `Get Orchestrator Asset does not work with assets of type Credential.`: read it with **Get Credential**, which returns separate `Username` and `Password` outputs.
- A **Secret** asset fails with `Invalid asset type was specified for asset '<name>'.`: read it with **Get Secret**, which returns a `SecureString`.
- `FolderPath` is available via the Orchestrator connection context (inherited from the base activity class) and can be configured in the activity's Orchestrator scope.
