using System.Collections.Generic;
using UnityEngine;

namespace U3DWorkflow.Core
{
    /// <summary>
    /// Standard multi-region contract for additive Unity 6 scenes (u3d-world-expansion).
    /// </summary>
    public interface IRegionController
    {
        string RegionId { get; }
        Bounds WorldBounds { get; }
        Vector3 LocalOrigin { get; }
        int IndependentSeed { get; }
        IReadOnlyList<string> CameraPresetNames { get; }

        void OnRegionLoaded();
        void OnRegionUnloading();
    }
}
