// UI Automation, the accessibility service of Windows, as its COM interfaces declare it. The older .NET wrapper around it has no time limits
// and reads the classic controls several times slower. _VtblGapN_M stands for M methods that are not used here.
using System;
using System.Drawing;
using System.Runtime.InteropServices;

namespace Air
{
    [StructLayout(LayoutKind.Sequential)]
    public struct Rect
    {
        public int Left, Top, Right, Bottom;
        public Rectangle Box { get { return Rectangle.FromLTRB(Left, Top, Math.Max(Left, Right), Math.Max(Top, Bottom)); } }
    }

    [ComImport, Guid("e22ad333-b25f-460c-83d0-0581107395c9")] class CUIAutomation8 { }

    [ComImport, Guid("34723aff-0c9d-49d0-9896-7ab52df8cd8a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAutomation
    {
        void _VtblGap1_5();
        IElement GetFocusedElement();
        void _VtblGap2_1();
        IElement ElementFromHandleBuildCache(IntPtr window, ICacheRequest request);
        IElement ElementFromPointBuildCache(Point at, ICacheRequest request);
        void _VtblGap3_1();
        ITreeWalker CreateTreeWalker(ICondition condition);
        void _VtblGap4_4();
        ICondition ControlViewCondition();
        void _VtblGap5_1();
        ICacheRequest CreateCacheRequest();
        void _VtblGap6_2();
        ICondition CreatePropertyCondition(int property, [MarshalAs(UnmanagedType.Struct)] object value);
        void _VtblGap7_1();
        ICondition CreateAndCondition(ICondition a, ICondition b);
        void _VtblGap8_2();
        ICondition CreateOrCondition(ICondition a, ICondition b);
        void _VtblGap9_30();
        void SetAutoSetFocus(int yes);
        void _VtblGap10_1();
        void SetConnectionTimeout(uint milliseconds);
        void _VtblGap11_1();
        void SetTransactionTimeout(uint milliseconds);
    }

    [ComImport, Guid("352ffba8-0973-437c-a61f-f64cafd81df9"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ICondition { }

    [ComImport, Guid("4042c624-389c-4afc-a630-9df854a541fc"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ITreeWalker
    {
        void _VtblGap1_6();
        IElement GetParentElementBuildCache(IElement element, ICacheRequest request);
    }

    [ComImport, Guid("b32a92b5-bc25-4078-9c08-d7ee95c48e03"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ICacheRequest
    {
        void AddProperty(int property);
        void _VtblGap1_3();
        void SetTreeScope(int scope);
        void _VtblGap2_1();
        void SetTreeFilter(ICondition filter);
    }

    [ComImport, Guid("14314595-b4bc-4055-95f2-58f2e42c9855"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IElements
    {
        int Length();
        IElement GetElement(int index);
    }

    [ComImport, Guid("d22108aa-8ac5-49a5-837b-37bbb3d7591e"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IElement
    {
        void SetFocus();
        void _VtblGap1_1();
        IElement FindFirst(int scope, ICondition condition);
        void _VtblGap2_1();
        IElement FindFirstBuildCache(int scope, ICondition condition, ICacheRequest request);
        IElements FindAllBuildCache(int scope, ICondition condition, ICacheRequest request);
        IElement BuildUpdatedCache(ICacheRequest request);
        [return: MarshalAs(UnmanagedType.Struct)] object GetCurrentPropertyValue(int property);
        void _VtblGap3_1();
        [return: MarshalAs(UnmanagedType.Struct)] object GetCachedPropertyValue(int property);
        void _VtblGap4_3();
        [return: MarshalAs(UnmanagedType.IUnknown)] object GetCurrentPattern(int pattern);
        void _VtblGap5_2();
        IElements GetCachedChildren();
        void _VtblGap6_33();
        int CachedControlType();
        void _VtblGap7_21();
        Rect CachedBoundingRectangle();
        void _VtblGap8_8();
        void GetClickablePoint(out Point at, out int got);
    }

    [ComImport, Guid("fb377fbe-8ea6-46d5-9c73-6499642d3059"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IInvoke { void Invoke(); }

    [ComImport, Guid("94cf8058-9b8d-4ab9-8bfd-4cd0a33c8c70"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IToggle { void Toggle(); }

    [ComImport, Guid("a8efa66a-0fda-421a-9194-38021f3578ea"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ISelectionItem { void Select(); }

    [ComImport, Guid("5ed5202e-b2ac-47a6-b638-4b0bf140d78e"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ISelection { IElements GetCurrentSelection(); }

    [ComImport, Guid("619be086-1f4e-4ee4-bafa-210128738730"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IExpandCollapse { void Expand(); void Collapse(); int CurrentState(); }

    [ComImport, Guid("a94cd8b1-0844-4cd6-9d2d-640537ab39e9"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IValue
    {
        void SetValue([MarshalAs(UnmanagedType.BStr)] string value);
        [return: MarshalAs(UnmanagedType.BStr)] string CurrentValue();
        int CurrentIsReadOnly();
    }

    [ComImport, Guid("59213f4f-7346-49e5-b120-80555987a148"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IRangeValue
    {
        void SetValue(double value); double CurrentValue(); int CurrentIsReadOnly(); double CurrentMaximum(); double CurrentMinimum();
    }

    [ComImport, Guid("88f4d42a-e881-459d-a77c-73bbbb7e02dc"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IScroll
    {
        void Scroll(int across, int down);
        void SetScrollPercent(double across, double down);
        double AcrossPercent();
        double DownPercent();
        double AcrossView();
        double DownView();
        int Across();
        int Down();
    }

    [ComImport, Guid("b488300f-d015-4f19-9c29-bb595e3645ef"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IScrollItem { void ScrollIntoView(); }

    [ComImport, Guid("32eba289-3583-42c9-9c59-3b6d9a1e9b6a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IText
    {
        void _VtblGap1_2();
        ITextRanges GetSelection();
        ITextRanges GetVisibleRanges();
        ITextRange DocumentRange();
    }

    [ComImport, Guid("ce4ae76a-e717-4c98-81ea-47371d028eb6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ITextRanges { int Length(); ITextRange GetElement(int index); }

    [ComImport, Guid("a543cc6a-f4ae-494b-8239-c814481187a8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ITextRange
    {
        void _VtblGap1_9();
        [return: MarshalAs(UnmanagedType.BStr)] string GetText(int most);
        void _VtblGap2_1();
        int MoveEndpointByUnit(int end, int unit, int count);
    }

    /// The numbers UI Automation uses for what is read and asked here.
    static class Uia
    {
        public const int RuntimeId = 30000,
            Rectangle = 30001, ControlType = 30003, Kind = 30004, Name = 30005, Accelerator = 30006, AccessKey = 30007, Focused = 30008,
            Enabled = 30010, ClassName = 30012, Help = 30013, LabeledBy = 30018, Password = 30019, Handle = 30020, Offscreen = 30022,
            Framework = 30024, CanExpand = 30028, IsGridItem = 30029, CanInvoke = 30031,
            IsRange = 30033, CanScroll = 30034, CanSelect = 30036, HasText = 30040, CanToggle = 30041, HasValue = 30043, Value = 30045,
            ReadOnly = 30046, Range = 30047, Expanded = 30070, Selected = 30079, Toggled = 30086, Description = 30094, OldState = 30096,
            AriaRole = 30101, AriaProperties = 30102;

        public const int InvokePattern = 10000,
            SelectionPattern = 10001, ValuePattern = 10002, RangePattern = 10003, ScrollPattern = 10004, ExpandPattern = 10005,
            SelectionItemPattern = 10010, TextPattern = 10014, TogglePattern = 10015, ScrollItemPattern = 10017;

        public const int Button = 50000,
            Calendar = 50001, CheckBox = 50002, ComboBox = 50003, Edit = 50004, Link = 50005, Image = 50006, ListItem = 50007, List = 50008,
            Menu = 50009, MenuBar = 50010, MenuItem = 50011, ProgressBar = 50012, RadioButton = 50013, ScrollBar = 50014, Slider = 50015,
            Spinner = 50016, StatusBar = 50017, Tab = 50018, TabItem = 50019, Text = 50020, ToolBar = 50021, ToolTip = 50022, Tree = 50023,
            TreeItem = 50024, Custom = 50025, Group = 50026, Thumb = 50027, DataGrid = 50028, DataItem = 50029, Document = 50030,
            SplitButton = 50031, Window = 50032, Pane = 50033, Header = 50034, HeaderItem = 50035, Table = 50036, TitleBar = 50037, Separator = 50038;
    }
}
