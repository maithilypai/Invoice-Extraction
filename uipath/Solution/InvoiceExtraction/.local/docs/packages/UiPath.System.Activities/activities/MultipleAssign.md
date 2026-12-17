# Multiple Assign

`UiPath.Core.Activities.MultipleAssign`

Assigns values to multiple variables in sequence.

**Package:** `UiPath.System.Activities`
**Category:** Workflow > Control

## Properties

### Configuration

| Name | Display Name | Type | Required | Default | Description |
|------|-------------|------|----------|---------|-------------|
| `AssignOperations` | Assign Operations | `List<AssignOperation>` | Yes | One empty assignment | The ordered list of assignments configured by the designer. This property is hidden in the property grid. |

Each assignment contains:

| Name | Kind | Type | Required | Description |
|------|------|------|----------|-------------|
| `To` | `OutArgument` | Inferred | Yes | The variable or argument to assign to. |
| `Value` | `InArgument` | Inferred | Yes | The expression to assign. |

## XAML Example

```xml
<ui:MultipleAssign DisplayName="Multiple Assign">
  <ui:MultipleAssign.AssignOperations>
    <scg:List x:TypeArguments="ui:AssignOperation">
      <ui:AssignOperation>
        <ui:AssignOperation.To>
          <OutArgument x:TypeArguments="x:String">[firstName]</OutArgument>
        </ui:AssignOperation.To>
        <ui:AssignOperation.Value>
          <InArgument x:TypeArguments="x:String">["Ada"]</InArgument>
        </ui:AssignOperation.Value>
      </ui:AssignOperation>
      <ui:AssignOperation>
        <ui:AssignOperation.To>
          <OutArgument x:TypeArguments="x:String">[lastName]</OutArgument>
        </ui:AssignOperation.To>
        <ui:AssignOperation.Value>
          <InArgument x:TypeArguments="x:String">["Lovelace"]</InArgument>
        </ui:AssignOperation.Value>
      </ui:AssignOperation>
      <ui:AssignOperation>
        <ui:AssignOperation.To>
          <OutArgument x:TypeArguments="x:Int32">[age]</OutArgument>
        </ui:AssignOperation.To>
        <ui:AssignOperation.Value>
          <InArgument x:TypeArguments="x:Int32">[36]</InArgument>
        </ui:AssignOperation.Value>
      </ui:AssignOperation>
    </scg:List>
  </ui:MultipleAssign.AssignOperations>
</ui:MultipleAssign>
```

Namespaces: `xmlns="http://schemas.microsoft.com/netfx/2009/xaml/activities"`, `xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"`, `xmlns:ui="clr-namespace:UiPath.Core.Activities;assembly=UiPath.System.Activities"`, and `xmlns:scg="clr-namespace:System.Collections.Generic;assembly=System.Private.CoreLib"` (Windows and Cross-platform projects on .NET). In Windows-Legacy (.NET Framework) projects use `assembly=mscorlib` instead.

## Notes

- Assignments execute in list order.
- If an assignment fails, the activity wraps the original exception with a message that identifies the failed value and target expressions.
- `Value` and `To` types must be compatible.
- `AssignOperation.Value` and `AssignOperation.To` are **untyped** `InArgument` / `OutArgument`: bind each in element form, with `x:TypeArguments` naming its type. The attribute form (`To="[firstName]"`, `Value="[36]"`) fails to load: `Set property 'UiPath.Core.Activities.AssignOperation.To' threw an exception`.
- The assignments go inside an explicit `scg:List`. The property starts with one empty assignment, and assignments written directly under `AssignOperations` are added after it, which fails validation: `'To' argument is required in assign operation number '1'`.
