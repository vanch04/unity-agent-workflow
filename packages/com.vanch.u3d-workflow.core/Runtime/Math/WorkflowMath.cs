using UnityEngine;

namespace U3DWorkflow.Core
{
    /// <summary>
    /// Pipeline-agnostic math & coordinate helpers shared across terrain sculpting,
    /// mesh builders, and runtime world systems.
    /// </summary>
    public static class WorkflowMath
    {
        /// <summary>
        /// GLSL-style smoothstep returning 0..1 as x moves from edge0 to edge1.
        /// Prefer this over Mathf.SmoothStep (which interpolates output values rather than remapping edges).
        /// </summary>
        public static float SmoothStepEdge(float edge0, float edge1, float x)
        {
            if (Mathf.Approximately(edge0, edge1))
                return x < edge0 ? 0f : 1f;

            float t = Mathf.Clamp01((x - edge0) / (edge1 - edge0));
            return t * t * (3f - 2f * t);
        }

        /// <summary>
        /// Converts a Right-Handed Z-up point (e.g. Blender) into Unity Left-Handed Y-up space.
        /// </summary>
        public static Vector3 RightHandedZUpToUnity(Vector3 rhZUp)
        {
            return new Vector3(rhZUp.x, rhZUp.z, rhZUp.y);
        }

        /// <summary>
        /// Converts a Right-Handed Y-up point (e.g. glTF) into Unity Left-Handed Y-up space.
        /// </summary>
        public static Vector3 RightHandedYUpToUnity(Vector3 rhYUp)
        {
            return new Vector3(-rhYUp.x, rhYUp.y, rhYUp.z);
        }
    }
}
